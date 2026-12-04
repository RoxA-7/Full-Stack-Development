"""Manual-launch browser checks against the CW1 API with the CW2 extensions.

Run from the full repository root: python -m dev.cw2_browser_smoke
Requires local MongoDB, Python Playwright with Edge, and installed frontend dependencies.
The frontend ZIP includes this script as reference code, not a standalone test runner.
"""
import json
import re
import secrets
import socket
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

import bcrypt
from bson import ObjectId
from playwright.sync_api import expect, sync_playwright
from pymongo import MongoClient
from werkzeug.serving import make_server

from vinyl_api import create_app


def passed(test, message):
    print(f"PASS {test}: {message}", flush=True)


def browser_page(browser, **options):
    page = browser.new_page(**options)
    page.emulate_media(reduced_motion='reduce')  # Keep fixed picks in tests unrelated to autoplay.
    cors = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': 'api-user-agent',
            'Access-Control-Allow-Methods': 'GET, OPTIONS'}

    def wikipedia(route):
        if route.request.method == 'OPTIONS':
            route.fulfill(status=204, headers=cors)
            return
        params = parse_qs(urlsplit(route.request.url).query)
        if params.get('generator') == ['search']:
            assert 'authorization' not in route.request.headers
            term = params.get('gsrsearch', [''])[0]
            pages = [{'title': 'Discovery (Daft Punk album)', 'index': 1,
                      'fullurl': 'https://en.wikipedia.org/wiki/Discovery_(Daft_Punk_album)'}] if term == 'Discovery Daft Punk' else []
            route.fulfill(headers=cors, json={'query': {'pages': pages}})
            return
        article = {'title': 'LP record', 'fullurl': 'https://en.wikipedia.org/wiki/LP_record'}
        if params.get('titles') in (['Miles Davis'], ['Blondie']):
            artist = params['titles'][0]
            article = {'title': artist, 'fullurl': 'https://en.wikipedia.org/wiki/' + artist.replace(' ', '_')}
        route.fulfill(headers=cors, json={'query': {'pages': [article]}})

    def apple(route):
        term = parse_qs(urlsplit(route.request.url).query).get('term', [''])[0]
        results = []
        if term == 'Miles Davis Bitches Brew':
            results.append({'artistName': 'Miles Davis', 'collectionName': 'Bitches Brew',
                            'collectionViewUrl': 'https://music.apple.com/us/album/bitches-brew/168376392'})
        if term == 'Blondie Heart Of Glass':
            results.append({'artistName': 'Blondie', 'collectionName': 'Heart Of Glass',
                            'collectionViewUrl': 'https://music.apple.com/us/album/heart-of-glass/123456789'})
        route.fulfill(headers=cors, json={'results': results})

    page.route('https://en.wikipedia.org/w/api.php?*', wikipedia)
    page.route('https://itunes.apple.com/search?*', apple)
    page.route('https://flagcdn.com/*.svg', lambda route: route.fulfill(content_type='image/svg+xml',
        body='<svg xmlns="http://www.w3.org/2000/svg" width="28" height="19"><rect width="28" height="19" fill="#a12b21"/></svg>'))
    return page


def authenticate(page, name, password, *, register=False):
    page.wait_for_load_state('networkidle')
    page.get_by_label('Username', exact=True).fill(name)
    page.get_by_label('Password', exact=True).fill(password)
    page.get_by_role('dialog').get_by_role('button', name='Create account' if register else 'Sign in', exact=True).click()
    expect(page.get_by_role('button', name='Sign out')).to_be_visible()


def catalogue_checks(browser, base, release_url, discussion_url, db):
    # Insert public-only pagination fixtures in the disposable test database.
    db.releases.insert_many([{'title': f'Keyboard Test {index:02}', 'artists': [{'name': 'Fixture'}],
                              'country': 'UK', 'genres': ['Electronic'], 'styles': [], 'formats': [], 'labels': [], 'tracks': []}
                             for index in range(13)])
    page = browser_page(browser, viewport={'width': 320, 'height': 850})
    page.goto(base + '/releases?q=Keyboard+Test')
    expect(page.get_by_text('13 matching editions')).to_be_visible()
    page.keyboard.press('Tab')
    expect(page.get_by_role('link', name='Skip to content')).to_be_focused()
    assert page.locator('.skip-link').evaluate('(e) => getComputedStyle(e).outlineStyle') == 'solid'
    page.keyboard.press('Enter')
    expect(page.get_by_role('main')).to_be_focused()
    expect(page.get_by_label('Artist or title')).to_have_value('Keyboard Test')
    search = page.get_by_label('Artist or title')
    search.fill('Keyboard Test 12')
    search.press('Enter')
    expect(page.get_by_text('1 matching editions')).to_be_visible()
    search.fill('Keyboard Test')
    search.press('Enter')
    expect(page.get_by_text('13 matching editions')).to_be_visible()
    page.get_by_role('button', name='Next', exact=True).focus()
    page.keyboard.press('Enter')
    expect(page.get_by_text('Page 2 of 2')).to_be_visible()
    expect(page.get_by_role('heading', name='Release editions')).to_be_focused()
    expect(page.get_by_role('link', name='Keyboard Test 12')).to_be_visible()
    passed('UX-01', 'Tab/Enter reaches the main landmark, search works by keyboard, and paging restores focus')

    for url, heading in ((base + '/releases', 'Release editions'),
                         (release_url, 'Side A revised fixture'),
                         (discussion_url, 'Groove Revised'), (base + '/sign-in', 'Sign in')):
        page.goto(url)
        expect(page.get_by_role('heading', name=heading, exact=True)).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), url
        if url == release_url:
            region = page.get_by_role('region', name='Scrollable track table')
            expect(region).to_be_visible()
            expect(region).to_have_css('scrollbar-width', 'none')
            assert region.evaluate('(e) => e.scrollWidth > e.clientWidth')
            region.focus()
            expect(region).to_be_focused()
            region.press('ArrowRight')
            page.wait_for_function("document.querySelector('.track-panel').scrollLeft > 0")
    page.goto(base + '/releases?q=Keyboard+Test')
    toggle = page.get_by_role('button', name='Refine catalogue')
    expect(toggle).to_have_attribute('aria-expanded', 'false')
    toggle.click()
    expect(page.get_by_label('Genre', exact=True)).to_be_visible()
    page.get_by_role('button', name='Rock', exact=True).click()
    expect(page).to_have_url(re.compile('genre=Rock'))
    expect(page.get_by_role('button', name='Rock', exact=True)).to_have_attribute('aria-pressed', 'true')
    expect(page.get_by_text('0 matching editions')).to_be_visible()
    page.get_by_role('button', name='Rock', exact=True).click()
    expect(page.get_by_text('13 matching editions')).to_be_visible()
    passed('UX-02', '320 px layout, scrollbar-free keyboard scrolling in the track table, expandable filters and reversible quick genres')
    page.close()

    # Begin with two editions to verify that missing picks do not prevent browsing.
    featured_id = db.releases.insert_one({'_id': ObjectId('490c5702e5f64e2ba502e5fa'), 'title': 'Heart Of Glass',
        'artists': [{'name': 'Blondie'}], 'year': 1979, 'country': 'UK', 'discogs_release_id': 111692,
        'genres': ['Rock'], 'styles': [], 'formats': [], 'labels': [], 'tracks': []}).inserted_id
    db.releases.insert_one({'title': 'Discovery', 'artists': [{'name': 'Daft Punk'}], 'year': 2001,
        'country': 'UK & Europe', 'discogs_release_id': 662, 'genres': ['Electronic'],
        'styles': [], 'formats': [], 'labels': [], 'tracks': []})
    page = browser_page(browser, viewport={'width': 390, 'height': 850})
    page.goto(base + '/releases?q=Keyboard+Test')
    crate = page.get_by_role('region', name='The listening crate')
    explore = crate.get_by_role('button', name='Explore picks')
    expect(explore).to_have_attribute('aria-expanded', 'false')
    explore.press('Enter')
    expect(crate.get_by_role('link', name='Heart Of Glass', exact=True)).to_have_attribute('href', f'/releases/{featured_id}')
    expect(crate.get_by_text('1 / 2', exact=False)).to_be_visible()
    picks_tab = crate.get_by_role('tab', name='Picks')
    links = crate.get_by_role('tab', name='Links')
    expect(picks_tab).to_have_attribute('aria-selected', 'true')
    picks_tab.press('ArrowRight')
    expect(links).to_be_focused()
    expect(links).to_have_attribute('aria-selected', 'true')
    featured_links = crate.get_by_role('tabpanel', name='Links')
    expect(page.get_by_role('dialog')).to_have_count(0)
    expect(crate.get_by_role('article', name='Featured edition')).to_have_count(0)
    expect(featured_links.get_by_role('link', name=re.compile(r'Apple Music.*Heart Of Glass'))).to_be_visible()
    expect(featured_links.get_by_role('link', name=re.compile(r'Wikipedia.*Blondie'))).to_be_visible()
    expect(featured_links.get_by_role('link', name=re.compile('Original edition #111692'))).to_be_visible()
    expect(featured_links.get_by_role('link', name='More by this artist')).to_have_attribute('href', '/releases?q=Blondie')
    back = crate.get_by_role('button', name='Previous featured edition')
    relative_top = '(e) => e.getBoundingClientRect().top - e.closest(".crate").getBoundingClientRect().top'
    position = back.evaluate(relative_top)
    back.press('Enter')
    expect(back).to_be_focused()
    expect(crate.get_by_role('link', name='Discovery', exact=True)).to_be_visible()
    assert abs(position - back.evaluate(relative_top)) < 1
    expect(featured_links.get_by_text('No exact Apple Music album match.')).to_be_visible()
    expect(featured_links.get_by_role('link', name=re.compile(r'Apple Music.*Heart Of Glass'))).to_have_count(0)
    expect(featured_links.get_by_role('link', name=re.compile('Original edition #662'))).to_be_visible()
    links.press('Home')
    expect(picks_tab).to_be_focused()
    expect(crate.get_by_role('article', name='Featured edition').get_by_role('link', name='Discovery')).to_be_visible()
    expect(page.get_by_text('13 matching editions')).to_be_visible()
    crate.get_by_role('link', name='Discovery', exact=True).press('Enter')
    expect(page.get_by_role('heading', name='Discovery', level=1)).to_be_visible()
    passed('UX-03', 'mobile keyboard tabs switch Picks and Links in place; flipping keeps Links selected and Picks returns to the same edition')
    page.close()

    for width in (1280, 390):
        page = browser_page(browser, viewport={'width': width, 'height': 650})
        page.goto(base + '/releases?q=Keyboard+Test')
        expect(page.get_by_text('13 matching editions')).to_be_visible()
        main = page.get_by_role('main')
        header, footer = page.locator('.site-header'), page.locator('.site-footer')
        if width == 1280:
            for edge_width in (1920, 1280, 820, 390, 320):
                page.set_viewport_size({'width': edge_width, 'height': 650})
                logo = header.locator('.brand').bounding_box()
                actions = header.locator('.header-actions').bounding_box()
                footer_left = footer.locator('.shell-frame > span').first.bounding_box()
                footer_right = footer.locator('.footer-source').bounding_box()
                search = header.get_by_role('search').bounding_box()
                assert abs(logo['x'] - footer_left['x']) < 1 and 8 <= logo['x'] <= 16, edge_width
                assert abs(edge_width - 12 - actions['x'] - actions['width']) < 1, edge_width
                assert abs(edge_width - 12 - footer_right['x'] - footer_right['width']) < 1, edge_width
                assert abs(2 * search['x'] + search['width'] - edge_width) < 1, edge_width
                assert logo['x'] + logo['width'] < actions['x'], edge_width
            page.set_viewport_size({'width': width, 'height': 650})
        initial = (header.bounding_box(), footer.bounding_box())
        assert initial[0]['y'] == 0 and abs(initial[1]['y'] + initial[1]['height'] - 650) < 1
        pager = page.get_by_role('navigation', name='Release pages')
        expect(pager).to_be_in_viewport()
        page_bar = pager.bounding_box()
        selector = '#catalogue-results' if width >= 1200 else '#catalogue-body'
        scroller = page.locator(selector)
        if width >= 1200:
            rails = [page.locator('.filter-panel'), page.locator('.crate-panel')]
            rail_boxes = [rail.bounding_box() for rail in rails]
            assert all(box['y'] == initial[0]['height'] and abs(box['y'] + box['height'] - initial[1]['y']) < 1 for box in rail_boxes)
        box = scroller.bounding_box()
        page.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
        page.mouse.wheel(0, 1100)
        page.wait_for_function('(selector) => document.querySelector(selector).scrollTop > 0', arg=selector)
        assert page.evaluate('window.scrollY') == 0
        assert (header.bounding_box(), footer.bounding_box()) == initial
        assert pager.bounding_box() == page_bar
        if width >= 1200:
            assert [rail.bounding_box() for rail in rails] == rail_boxes
            right_rail = rails[1]
            expect(right_rail).to_have_css('overflow-y', 'clip')
            page.mouse.move(rail_boxes[1]['x'] + 70, rail_boxes[1]['y'] + 120)
            page.mouse.wheel(0, 500)
            assert right_rail.evaluate('(el) => el.scrollTop') == 0
        pager.get_by_role('button', name='Next').click()
        expect(pager.get_by_text('Page 2 of 2')).to_be_visible()
        current_path = page.url
        sign_in = page.locator('.header-signin')
        sign_in.click()
        modal = page.get_by_role('dialog', name='Sign in')
        expect(modal.get_by_label('Username')).to_be_focused()
        modal.get_by_role('button', name='Create an account').click()
        expect(page.get_by_role('dialog', name='Create an account')).to_be_visible()
        expect(page).to_have_url(current_path)
        page.keyboard.press('Escape')
        expect(sign_in).to_be_focused()
        expect(pager.get_by_text('Page 2 of 2')).to_be_visible()
        page.close()
    passed('UX-04', 'header and footer align to the page edges from 320 to 1920 px; centred search, fixed bars and desktop rails')

    # Supply all five picks for the desktop layout and a separate pressing-provenance fixture.
    db.releases.insert_many([{'title': title, 'artists': [{'name': artist}], 'year': year, 'country': market,
        'discogs_release_id': source_id, 'genres': [genre], 'styles': [], 'formats': [], 'labels': [], 'tracks': []}
        for title, artist, year, genre, market, source_id in (
            ('My Baby Just Cares For Me', 'Nina Simone', 1987, 'Jazz', 'UK', 90001),
            ("Let's Dance", 'David Bowie', 1983, 'Pop', 'Europe', 127166),
            ('Bitches Brew', 'Miles Davis', 1970, 'Jazz', 'US', 37006),
            ('Songs In The Key Of Life', 'Stevie Wonder', 1976, 'Funk / Soul', 'Netherlands', 171936),
        )])
    page = browser_page(browser, viewport={'width': 1920, 'height': 900})
    page.goto(base + '/releases?q=Keyboard+Test')
    expect(page.get_by_text('13 matching editions')).to_be_visible()
    left = page.locator('.filter-panel').bounding_box()
    centre = page.locator('.results').bounding_box()
    right = page.locator('.crate-panel').bounding_box()
    assert 0 <= left['x'] < 90 and right['x'] + right['width'] > 1830
    assert abs(left['x'] + left['width'] - centre['x']) < 1
    assert abs(centre['x'] + centre['width'] - right['x']) < 1
    assert centre['width'] > left['width'] + right['width']
    reading = page.get_by_role('region', name=re.compile('Vinyl reading'))
    expect(reading.get_by_role('link')).to_have_count(6)
    expect(reading.get_by_role('link', name='LP record')).to_have_attribute('href', 'https://en.wikipedia.org/wiki/LP_record')
    expect(reading.get_by_role('link', name='Record Store Day')).to_have_attribute('href', 'https://en.wikipedia.org/wiki/Record_Store_Day')
    filter_panel = page.locator('.filter-panel')
    expect(filter_panel).to_have_css('overflow-y', 'clip')
    assert filter_panel.evaluate('''rail => {
        const bounds = rail.getBoundingClientRect();
        const top = rail.querySelector('.filter-title').getBoundingClientRect().top - bounds.top;
        const bottom = bounds.bottom - rail.querySelector('.wiki-reading li:last-child a').getBoundingClientRect().bottom;
        return top < 24 && bottom < 24 && Math.abs(top - bottom) < 2 && rail.scrollHeight === rail.clientHeight;
    }''')
    filter_panel.hover()
    page.mouse.wheel(0, 500)
    assert filter_panel.evaluate('el => el.scrollTop') == 0
    page.set_viewport_size({'width': 1280, 'height': 500})
    filter_panel.get_by_role('button', name='Advanced filters').click()
    expect(page.get_by_role('dialog', name='Advanced filters').get_by_label('Genre', exact=True)).to_be_visible()
    page.keyboard.press('Escape')
    filter_panel.get_by_role('button', name='Vinyl reading').click()
    expect(page.get_by_role('dialog', name='Vinyl reading').get_by_role('link')).to_have_count(6)
    page.keyboard.press('Escape')
    page.set_viewport_size({'width': 1920, 'height': 900})
    index = page.locator('.crate-index')
    pick_card = page.get_by_role('article', name='Featured edition')
    pick_size = pick_card.bounding_box()
    pick_action = pick_card.locator('.spotlight-action').bounding_box()
    index.get_by_role('button', name=re.compile('Discovery')).click()
    expect(page.get_by_role('link', name='Discovery', exact=True)).to_be_visible()
    assert pick_card.bounding_box() == pick_size and pick_card.locator('.spotlight-action').bounding_box() == pick_action
    for height, visible_rows in [(440, 0), (540, 0), (650, 0), (720, 1), (900, 5)]:
        page.set_viewport_size({'width': 1280, 'height': height})
        expect(pick_card).to_be_in_viewport(ratio=1)
        expect(pick_card.locator('.spotlight-action')).to_be_in_viewport(ratio=1)
        visible_buttons = index.get_by_role('button')
        expect(visible_buttons).to_have_count(visible_rows)
        for button in visible_buttons.all():
            expect(button).to_be_in_viewport(ratio=1)
        assert page.locator('.crate-panel').evaluate('(rail) => rail.scrollTop') == 0
    page.set_viewport_size({'width': 1920, 'height': 900})
    index.get_by_role('button', name=re.compile('Songs In The Key Of Life')).click()
    expect(pick_card.get_by_role('link', name='Songs In The Key Of Life')).to_be_in_viewport()
    expect(page.get_by_text('5 / 5', exact=False)).to_be_visible()
    page.get_by_role('button', name='Next featured edition').click()
    expect(pick_card.get_by_role('link', name='Heart Of Glass')).to_have_attribute('href', f'/releases/{featured_id}')
    expected_picks = ['Heart Of Glass', 'Discovery', 'My Baby Just Cares For Me', "Let's Dance", 'Songs In The Key Of Life']
    expect(index.locator('strong')).to_have_text(expected_picks)
    index.get_by_role('button', name=re.compile("Let's Dance")).click()
    expect(page.get_by_text('4 / 5', exact=False)).to_be_visible()
    page.reload()
    expect(index.locator('strong')).to_have_text(expected_picks)
    expect(pick_card.get_by_role('link', name='Heart Of Glass')).to_have_attribute('href', f'/releases/{featured_id}')
    page.get_by_label('Sort by').select_option('title:desc')
    expect(page).to_have_url(re.compile('direction=desc'))
    expect(page.locator('.catalogue-card h3 a').first).to_have_text('Keyboard Test 12')
    page.get_by_label('Artist or title').fill('Keyboard Test 10')
    page.get_by_label('Artist or title').press('Enter')
    expect(page).to_have_url(re.compile(r'q=Keyboard(?:%20|\+)Test(?:%20|\+)10.*direction=desc'))
    expect(page.get_by_text('1 matching editions')).to_be_visible()
    page.close()
    verify_picks_rotation(browser, base, expected_picks)
    passed('UX-05', 'Picks fit at five desktop heights; seven-second autoplay, synchronized selection, pauses and wrap; fixed rails and URL sorting')

    page = browser_page(browser, viewport={'width': 1280, 'height': 650})
    stats_requests = []
    page.on('request', lambda r: stats_requests.append(r.url) if '/api/v1/stats/genres?' in r.url else None)
    page.goto(base + '/releases?q=Keyboard+Test')
    crate = page.get_by_role('region', name='The listening crate')
    expect(crate.get_by_role('link', name='Heart Of Glass', exact=True)).to_be_visible()
    assert not stats_requests
    library = page.get_by_role('region', name='My Library')
    next_pick = crate.get_by_role('button', name='Next featured edition')
    market_tab = crate.get_by_role('tab', name='Market')
    fixed_boxes = (library.bounding_box(), next_pick.bounding_box(), market_tab.bounding_box())
    market_tab.click()
    market_pane = crate.get_by_role('tabpanel', name='Market')
    expect(market_pane).to_have_css('scrollbar-width', 'none')
    market_profile = market_pane.get_by_role('region', name='In the archive')
    expect(market_profile.get_by_text('editions in Side A')).to_be_visible()
    expect(page.get_by_role('dialog')).to_have_count(0)
    rock = market_profile.get_by_role('link', name=re.compile(r'^Rock\b'))
    expect(rock).to_have_attribute('href', '/releases?country=UK&genre=Rock')
    browse = market_pane.get_by_role('link', name='Browse this market')
    browse.scroll_into_view_if_needed()
    expect(browse).to_be_in_viewport()
    assert fixed_boxes == (library.bounding_box(), next_pick.bounding_box(), market_tab.bounding_box())
    assert page.locator('.crate-panel').evaluate('(rail) => rail.scrollTop') == 0
    assert len(stats_requests) == 1 and parse_qs(urlsplit(stats_requests[0]).query)['country'] == ['UK']
    page.set_viewport_size({'width': 1280, 'height': 560})
    browse.scroll_into_view_if_needed()
    assert market_pane.evaluate('(pane) => pane.scrollTop') > 0
    next_pick.click()
    expect(market_tab).to_have_attribute('aria-selected', 'true')
    expect(next_pick).to_be_focused()
    expect(market_pane.get_by_role('link', name='Discovery', exact=True)).to_be_in_viewport(ratio=1)
    assert market_pane.evaluate('(pane) => pane.scrollTop') == 0
    expect(market_profile.get_by_role('link', name=re.compile(r'^Electronic\b'))).to_have_attribute('href', '/releases?country=UK%20%26%20Europe&genre=Electronic')
    expect(market_pane.get_by_role('button', name='View market map')).to_have_count(0)
    crate.get_by_role('button', name='Previous featured edition').click()
    page.set_viewport_size({'width': 1280, 'height': 440})
    market_pane.evaluate('(pane) => pane.scrollTop = 0')
    market_pane.hover()
    page.mouse.wheel(0, 120)
    page.wait_for_function("document.getElementById('crate-pane-Market').scrollTop > 0")
    assert page.locator('.crate-panel').evaluate('(rail) => rail.scrollTop') == 0
    rock.scroll_into_view_if_needed()
    expect(rock).to_be_in_viewport()
    rock.click()
    expect(page.get_by_text('1 matching editions')).to_be_visible()
    assert parse_qs(urlsplit(page.url).query) == {'country': ['UK'], 'genre': ['Rock']}
    page.close()
    passed('UX-08', 'Market flips return the pane to the top without moving focus; no scrollbar on short desktops; combined filters work')

    page = browser_page(browser, viewport={'width': 1280, 'height': 650})
    origin = base + '/releases?q=Keyboard+Test&genre=Electronic&country=UK&direction=desc&page=2'
    page.goto(origin)
    row = page.get_by_role('link', name='Keyboard Test 00', exact=True)
    expect(page.get_by_text('Page 2 of 2')).to_be_visible()
    row.click()
    expect(page.get_by_role('heading', name='Keyboard Test 00', level=1)).to_be_visible()
    page.reload()
    page.get_by_role('link', name='Back to catalogue').click()
    expect(page.get_by_text('Page 2 of 2')).to_be_visible()
    assert parse_qs(urlsplit(page.url).query) == parse_qs(urlsplit(origin).query)
    expect(row).to_be_focused()
    expect(row).to_be_in_viewport()
    facets = page.get_by_role('list', name='Active filters')
    facets.get_by_role('button', name='Remove market filter: UK').click()
    expect(page.get_by_role('heading', name='Release editions')).to_be_focused()
    expect(facets.get_by_role('button', name='Remove genre filter: Electronic')).to_be_visible()
    assert parse_qs(urlsplit(page.url).query) == {'q': ['Keyboard Test'], 'genre': ['Electronic'], 'direction': ['desc']}
    page.close()
    passed('UX-09', 'returning from a reloaded edition restores catalogue search, filters, sort, page and focus')
    return featured_id


def verify_picks_rotation(browser, base, titles):
    page = browser_page(browser, viewport={'width': 1440, 'height': 900})
    page.clock.install()
    page.goto(base + '/releases')
    crate = page.get_by_role('region', name='The listening crate')
    card = crate.get_by_role('article', name='Featured edition')
    count = crate.locator('.crate-count')
    selected = crate.get_by_role('list', name='In this selection').get_by_role('button', pressed=True)

    def expect_pick(index):
        expect(card.get_by_role('link', name=titles[index], exact=True)).to_be_visible()
        expect(selected).to_contain_text(titles[index])
        expect(count).to_contain_text(f'{index + 1} / {len(titles)}')

    expect_pick(0)
    page.clock.fast_forward(7000)
    expect_pick(0)  # Reduced motion keeps the manual controls available without rotating.
    page.emulate_media(reduced_motion='no-preference')
    expect(count).to_have_attribute('aria-live', 'off')
    page.clock.fast_forward(6000)
    expect_pick(0)
    page.clock.fast_forward(1000)
    expect_pick(1)
    card.hover()
    page.clock.fast_forward(8000)
    expect_pick(1)
    page.mouse.move(2, 2)
    next_pick = crate.get_by_role('button', name='Next featured edition')
    next_pick.press('Enter')
    expect_pick(2)
    page.clock.fast_forward(8000)
    expect_pick(2)  # Focus inside the crate pauses rotation, even after a manual flip.
    for tab in ('Links', 'Market'):
        crate.get_by_role('tab', name=tab).click()
        page.mouse.move(2, 2)
        page.get_by_role('heading', name='Release editions').focus()
        page.clock.fast_forward(8000)
        expect(crate.get_by_role('tabpanel', name=tab).get_by_role('link', name=titles[2], exact=True)).to_be_visible()
    crate.get_by_role('tab', name='Picks').click()
    page.mouse.move(2, 2)
    page.get_by_role('heading', name='Release editions').focus()
    expect(count).to_have_attribute('aria-live', 'off')
    expect_pick(2)
    for index in (3, 4, 0):
        page.clock.fast_forward(7000)
        expect_pick(index)
    page.close()


def edition_discussion_checks(browser, base, release_url, discussion_url, db):
    page = browser_page(browser, viewport={'width': 1440, 'height': 900})
    map_requests = []
    def block_map(route):
        map_requests.append(route.request.url)
        route.abort()
    page.route('https://tiles.openfreemap.org/**', block_map)
    track_pages = {}

    def record_track_page(request):
        url = urlsplit(request.url)
        path = re.fullmatch(r'/api/v1(/releases/[0-9a-f]{24}/tracks)', url.path)
        if path:
            track_pages.setdefault(path[1], []).append(parse_qs(url.query)['page'][0])

    page.on('request', record_track_page)
    release_tracks = urlsplit(release_url).path + '/tracks'
    pending_table_read = []
    track_url = f'{base}/api/v1{release_tracks}?page=1&per_page=10'
    page.route(track_url, lambda route: pending_table_read.append(route))
    # Disposable guest fixture: two track shortcuts, one existing public comment, and a style neighbour.
    rid, tid = [ObjectId(part) for part in (urlsplit(release_url).path.split('/')[-1], urlsplit(discussion_url).path.split('/')[-1])]
    next_id = ObjectId()
    comment_id = ObjectId()
    db.releases.update_one({'_id': rid, 'tracks._id': tid}, {'$push': {'tracks.$.comments': {
        '_id': comment_id, 'username': 'fixture_listener', 'text': 'Existing public comment.', 'is_demo': False}}})
    db.releases.update_one({'_id': rid}, {'$set': {'genres': ['Rail test genre'], 'styles': ['Rail test style']},
        '$push': {'tracks': {'_id': next_id, 'title': 'Next groove', 'position': 'B1', 'order': 999, 'comments': []}}})
    db.releases.insert_one({'title': 'Rail recommendation', 'artists': [{'name': 'Test other artist'}],
                            'genres': ['Rail test genre'], 'styles': ['Rail test style'], 'tracks': []})
    db.releases.insert_many([{'title': f'Rail candidate {order:02}', 'artists': [{'name': 'Rail fixture artist'}],
        'genres': ['Rail test genre'], 'styles': ['Rail test style'] if order < 6 else [], 'tracks': []} for order in range(12)])
    db.releases.insert_one({'title': 'Another Smoke Artist record', 'artists': [{'name': 'Smoke Artist'}],
                            'genres': ['Different genre'], 'styles': [], 'year': 2020, 'tracks': []})
    with page.expect_request(track_url):
        page.goto(release_url)
    expect(page.get_by_role('heading', name='Track listing')).to_be_visible()
    layout = page.locator('app-edition-layout')
    left = layout.get_by_role('complementary', name='Edition file')
    right = layout.get_by_role('complementary', name='Explore this pressing')
    expect(left.get_by_role('link', name='Side A revised fixture')).to_be_visible()
    expect(right).to_have_css('overflow-y', 'clip')
    assert left.bounding_box()['x'] < layout.locator('.edition-main').bounding_box()['x']
    assert right.bounding_box()['x'] > layout.locator('.edition-main').bounding_box()['x']
    release_boxes = (left.bounding_box(), right.bounding_box())
    index = left.get_by_role('navigation', name='Track index')
    expect(index.get_by_role('link')).to_have_count(0)
    expect(index.get_by_text('3 tracks', exact=True)).to_be_visible()
    expect(left.get_by_role('region', name='Edition timeline')).to_have_count(0)
    expect(left.get_by_role('region', name='Archive context').get_by_role('listitem')).to_have_count(3)
    expect(left.get_by_role('region', name='Archive record').get_by_text('Side A catalogue')).to_be_visible()
    single_listing = left.get_by_role('button', name='Track listing', exact=True)
    expect(single_listing).to_have_count(1)
    anchor_box = single_listing.bounding_box()
    context = left.get_by_role('navigation', name='Edition sections')
    active_context = context.locator('[aria-current="location"]')
    expect(active_context).to_contain_text('Edition overview')
    expect(context.get_by_role('button')).to_have_count(0)
    overview_row = context.locator('.edition-section-row').bounding_box()
    single_listing.click()
    overlay = left.get_by_role('region', name='Track listing panel')
    first_track = overlay.get_by_role('link', name='Read discussion: Groove Revised')
    expect(overlay.get_by_role('status')).to_be_visible()
    page.unroute(track_url)
    pending_table_read.pop(0).continue_()
    expect(overlay.get_by_role('link')).to_have_count(3)
    expect(layout.get_by_role('region', name='Scrollable track table').get_by_role('row')).to_have_count(4)
    assert track_pages[release_tracks] == ['1']
    expect(overlay.get_by_role('button', name='Close track listing')).to_be_focused()
    overlay_box = overlay.bounding_box()
    assert abs(anchor_box['y'] - overlay_box['y']) <= 1 and overlay_box['x'] > left.bounding_box()['x']
    assert overlay_box['y'] + overlay_box['height'] < page.locator('.site-footer').bounding_box()['y']
    expect(active_context).to_contain_text('Edition overview')
    page.keyboard.press('Escape')
    expect(single_listing).to_be_focused()
    explore = right.get_by_role('region', name='Keep exploring')
    expect(explore.get_by_role('link').first).to_have_text(re.compile('Another Smoke Artist record.*Same artist: Smoke Artist'))
    recommendations = explore.get_by_role('region', name='Recommended editions')
    expect(recommendations.get_by_role('link')).to_have_count(10)
    expect(recommendations).to_have_css('scrollbar-width', 'none')
    expect(explore.get_by_role('link', name=re.compile('Rail recommendation.*Shared style: Rail test style'))).to_be_visible()
    expect(left.get_by_role('region', name='Edition summary')).to_be_in_viewport()
    expect(left.get_by_role('region', name='Pressing details')).to_be_in_viewport()
    expect(layout.locator('.edition-main').get_by_text('Label / catalogue no.')).to_have_count(0)
    actions = right.get_by_role('group', name='Edition actions')
    stats = right.get_by_role('region', name='Market in the archive')
    expect(stats).to_be_in_viewport()
    fixed_geometry = (actions.bounding_box(), stats.bounding_box())
    recommendations.hover()
    page.mouse.wheel(0, 1250)
    expect(recommendations.get_by_role('link').last).to_be_in_viewport()
    assert right.evaluate('(el) => el.scrollTop') == 0 and (actions.bounding_box(), stats.bounding_box()) == fixed_geometry
    expect(actions.get_by_role('button', name='Sign in to save')).to_be_visible()
    expect(left.get_by_role('button', name='Sign in to save')).to_have_count(0)
    expect(layout.locator('.edition-main').get_by_role('region', name='Keep exploring')).to_have_count(0)
    market = page.get_by_role('region', name='Release market', exact=True)
    expect(market.get_by_text('US', exact=True)).to_be_visible()
    assert not map_requests
    right.get_by_role('button', name='View market map').click()
    market_dialog = page.get_by_role('dialog', name='Release market map')
    expect(market_dialog.get_by_text('Map unavailable.', exact=False)).to_be_visible(timeout=16000)
    assert any('/styles/positron' in url for url in map_requests)
    expect(market_dialog.get_by_text('US', exact=True)).to_be_visible()
    page.keyboard.press('Escape')
    expect(right.get_by_role('button', name='View market map')).to_be_focused()
    single_listing.click()
    expect(first_track).to_be_visible()
    assert track_pages[release_tracks] == ['1']
    first_track.click()
    expect(page).to_have_url(discussion_url)
    expect(page.get_by_role('heading', name='Discussion', exact=True)).to_be_visible()
    expect(active_context).to_contain_text('Discussion')
    assert context.locator('.edition-section-row').bounding_box() == overview_row
    single_listing.click()
    expect(first_track).to_have_attribute('aria-current', 'page')
    assert track_pages[release_tracks] == ['1', '1']
    page.keyboard.press('Escape')
    expect(page.get_by_text('Existing public comment.')).to_be_visible()
    expect(page.get_by_text('Guest access is read-only.')).to_be_visible()
    expect(page.get_by_role('form', name='Comment editor')).to_have_count(0)
    expect(page.get_by_role('button', name='Edit comment')).to_have_count(0)
    expect(page.get_by_role('button', name='Delete comment')).to_have_count(0)
    comment_api = base + '/api/v1' + urlsplit(discussion_url).path + '/comments'
    assert page.request.get(comment_api).status == 200
    assert page.request.post(comment_api, data={'text': 'Guest write attempt'}).status == 401
    assert page.request.patch(comment_api + f'/{comment_id}', data={'text': 'Guest edit attempt'}).status == 401
    assert page.request.delete(comment_api + f'/{comment_id}').status == 401
    assert (left.bounding_box(), right.bounding_box()) == release_boxes
    next_track = overlay.get_by_role('link', name='Read discussion: Next groove')
    single_listing.click()
    next_track.click()
    expect(page.get_by_role('heading', name='Next groove', level=1)).to_be_visible()
    single_listing.click()
    expect(next_track).to_have_attribute('aria-current', 'page')
    expect(left.get_by_role('link', name='Side A revised fixture')).to_be_visible()
    expect(right.get_by_role('region', name='Release market', exact=True).get_by_text('US', exact=True)).to_be_visible()
    assert (left.bounding_box(), right.bounding_box()) == release_boxes
    expect(overlay.get_by_role('link', name='Open track table')).to_have_attribute('href', urlsplit(release_url).path + '#tracks-heading')
    page.keyboard.press('Escape')

    # Add otherwise equivalent editions to check the fixed index control at short, long and empty lengths.
    source = db.releases.find_one({'_id': rid})
    long_tracks = [{'_id': ObjectId(), 'title': f'Shortcut track {i}', 'position': f'A{i}', 'order': i, 'comments': []} for i in range(1, 13)]
    long_tracks[10]['comments'] = [{'_id': ObjectId(), 'username': 'fixture_listener', 'text': 'Visible fixture note.', 'is_demo': False} for _ in range(8)]
    long_tracks[10]['comments'].append({'_id': ObjectId(), 'username': 'demo_listener', 'text': 'Generated fixture note.',
        'created_at': '2026-01-01T00:00:00Z', 'is_demo': True})
    def clone_with_tracks(tracks):
        clone = {k: v for k, v in source.items() if k not in {'_id', 'discogs_release_id'}}
        return db.releases.insert_one({**clone, 'tracks': tracks}).inserted_id

    empty_id = clone_with_tracks([])
    long_id = clone_with_tracks(long_tracks)
    page.goto(f'{base}/releases/{empty_id}')
    expect(index.get_by_text('0 tracks', exact=True)).to_be_visible()
    expect(single_listing).to_have_count(1)
    empty_button = single_listing.bounding_box()
    single_listing.click()
    expect(overlay.get_by_text('No tracks listed.', exact=True)).to_be_visible()
    page.goto(f'{base}/releases/{long_id}')
    long_track_table = layout.get_by_role('region', name='Scrollable track table')
    long_track_path = f'/releases/{long_id}/tracks'
    expect(long_track_table.get_by_role('link', name='Shortcut track 1', exact=True)).to_be_visible()
    expect(index.get_by_text('12 tracks', exact=True)).to_be_visible()
    assert single_listing.bounding_box() == empty_button
    page.set_viewport_size({'width': 1280, 'height': 650})
    page.locator('.edition-main').evaluate('el => el.scrollTop = el.scrollHeight')
    context.get_by_role('button', name='Back to overview').click()
    expect(page.locator('#edition-heading')).to_be_focused()
    expect(active_context).to_contain_text('Edition overview')
    single_listing.click()
    tracks_scroll = overlay.get_by_role('region', name='All track discussions')
    expect(tracks_scroll.get_by_role('link')).to_have_count(10)
    expect(tracks_scroll).to_have_css('scrollbar-width', 'none')
    tracks_scroll.hover()
    page.mouse.wheel(0, 1000)
    expect(tracks_scroll.get_by_role('link')).to_have_count(12)
    assert track_pages[long_track_path] == ['1', '2']
    assert overlay.bounding_box()['y'] + overlay.bounding_box()['height'] < page.locator('.site-footer').bounding_box()['y']
    page.keyboard.press('Escape')
    expect(single_listing).to_be_focused()
    long_discussion = f'{base}/releases/{long_id}/tracks/{long_tracks[10]["_id"]}'
    page.goto(long_discussion + '?tracks=2')
    expect(active_context).to_contain_text('Discussion')
    demo_toggle = page.get_by_role('checkbox', name='Include clearly labelled demonstration comments')
    demo_badge = page.get_by_text(re.compile(r'^Demo .* generated$'))
    comment_pages = page.get_by_role('navigation', name='Comment pages')
    expect(demo_toggle).not_to_be_checked()
    expect(page.get_by_text('Visible fixture note.')).to_have_count(8)
    expect(demo_badge).to_have_count(0)
    demo_toggle.check()
    expect(demo_badge).to_be_visible()
    expect(comment_pages.get_by_text('Page 1 of 2')).to_be_visible()
    page_two = f'{base}/api/v1/releases/{long_id}/tracks/{long_tracks[10]["_id"]}/comments?page=2&per_page=8'
    page.route(page_two, lambda route: route.fulfill(status=503, json={}), times=1)
    comment_pages.get_by_role('button', name='Next').click()
    expect(page.get_by_role('button', name='Try again')).to_be_visible()
    expect(demo_toggle).to_be_checked()
    with page.expect_response(page_two):
        page.get_by_role('button', name='Try again').click()
    expect(comment_pages.get_by_text('Page 2 of 2')).to_be_visible()
    demo_toggle.uncheck()
    expect(page.get_by_text('Visible fixture note.')).to_have_count(8)
    expect(demo_badge).to_have_count(0)
    expect(comment_pages).to_have_count(0)
    page.locator('.edition-main').evaluate('el => el.scrollTop = el.scrollHeight')
    context.get_by_role('button', name='Back to discussion').click()
    expect(page.locator('#discussion-heading')).to_be_focused()
    expect(active_context).to_contain_text('Discussion')
    single_listing.click()
    return_listing = overlay.get_by_role('link', name='Open track table')
    expect(return_listing).to_have_attribute('href', f'/releases/{long_id}?tracks=2#tracks-heading')
    return_listing.click()
    expect(page).to_have_url(f'{base}/releases/{long_id}?tracks=2#tracks-heading')
    expect(page.get_by_role('heading', name='Track listing')).to_be_focused()
    expect(long_track_table.get_by_role('link', name='Shortcut track 11', exact=True)).to_be_visible()
    assert track_pages[long_track_path] == ['1', '2', '1', '2']
    single_listing.click()
    expect(tracks_scroll.get_by_role('link')).to_have_count(10)
    expect(tracks_scroll.get_by_role('link', name='Read discussion: Shortcut track 1', exact=True)).to_be_visible()
    expect(long_track_table.get_by_role('link', name='Shortcut track 11', exact=True)).to_be_visible()
    assert track_pages[long_track_path] == ['1', '2', '1', '2', '1']
    page.close()
    passed('UX-06', 'track overlay shares page one and preserves rail navigation; demo comment filtering, paging and retry stay in sync')


def pressing_and_market_checks(browser, base, db, pick):
    alternatives = db.releases.insert_many([{**{k: v for k, v in pick.items() if k != '_id'},
        'discogs_release_id': source, 'title': title, 'country': market, 'year': year,
        'labels': [{'name': 'Columbia', 'catalogue_number': code}],
        'formats': [{'name': 'Vinyl', 'descriptions': ['7"' if market == 'UK' else '12"']}]} for source, title, market, year, code in (
            (37006, 'Bitches Brew', 'US', 1970, 'DUPLICATE'),
            (5701, 'Bitches Brew', 'Japan', 1975, 'JP-1975'),
            (5702, 'Bitches Brew', 'UK', 1977, 'UK-1977'),
            (5703, 'Bitches Brew Live', 'France', 1975, 'NOT-EXACT'),
        )]).inserted_ids
    page = browser_page(browser, viewport={'width': 1280, 'height': 440})
    requests, comparisons = [], []
    page.on('request', lambda request: requests.append(request.url)
            if 'itunes.apple.com' in request.url or 'en.wikipedia.org' in request.url else
            comparisons.append(request.url) if '/api/v1/releases?title=Bitches' in request.url else None)
    page.goto(f"{base}/releases/{pick['_id']}")
    expect(page.get_by_role('heading', name='Bitches Brew', exact=True, level=1)).to_be_visible()
    page.get_by_role('button', name='Track listing').click()
    expect(page.get_by_role('region', name='Track listing panel').get_by_text('No tracks listed.')).to_be_visible()
    page.keyboard.press('Escape')
    archive_context = page.get_by_role('region', name='Archive context')
    expect(archive_context.get_by_role('link')).to_have_count(3)
    scoped_count = archive_context.get_by_role('link', name=re.compile('1970.*Jazz'))
    params = parse_qs(urlsplit(scoped_count.get_attribute('href')).query)
    assert params == {'year_min': ['1970'], 'year_max': ['1970'], 'genre': ['Jazz']}
    record = page.get_by_role('region', name='Archive record')
    expect(record.get_by_role('link', name='Discogs #37006')).to_have_attribute('href', 'https://www.discogs.com/release/37006')
    expect(record.get_by_text('Year only')).to_be_visible()
    expect(page.get_by_role('region', name='Edition content').get_by_role('link', name='Discogs #37006')).to_have_count(0)
    assert not requests and not comparisons
    page.get_by_role('button', name='References', exact=True).click()
    refs = page.get_by_role('region', name='External resources')
    expect(refs.get_by_role('link', name=re.compile('Original edition'))).to_be_visible()
    expect(refs.get_by_role('link', name=re.compile(r'Apple Music.*Bitches Brew'))).to_be_visible()
    expect(refs.get_by_role('link', name=re.compile(r'Wikipedia.*Miles Davis'))).to_be_visible()
    compare = page.get_by_role('region', name='Other editions')
    expect(compare.get_by_role('link')).to_have_count(2)
    expect(compare.get_by_role('link', name=re.compile('JP-1975'))).to_have_attribute('href', f'/releases/{alternatives[1]}')
    expect(compare.get_by_role('link', name=re.compile('UK.*1977.*\u2033.*UK-1977'))).to_be_in_viewport()
    assert len(requests) == 2 and len(comparisons) == 1
    page.keyboard.press('Escape')
    expect(refs).to_have_count(0)
    scoped_count.click()
    expect(page.get_by_role('heading', name='Release editions', exact=True)).to_be_visible()
    assert parse_qs(urlsplit(page.url).query) == params
    page.close()
    passed('UX-07', 'fixed archive context links to exact filters; the source card preserves date precision; References stays lazy')

    page = browser_page(browser, viewport={'width': 320, 'height': 820})
    page.goto(f"{base}/releases/{pick['_id']}")
    jumps = page.get_by_role('navigation', name='Quick edition navigation')
    expect(jumps).to_be_in_viewport()
    jumps.get_by_role('button', name='Tracks', exact=True).click()
    expect(page.get_by_role('heading', name='Track listing')).to_be_focused()
    jumps.get_by_role('button', name='Related editions').click()
    expect(page.locator('#edition-explore-mobile')).to_be_focused()
    expect(page.locator('.explore-mobile')).to_have_attribute('open', '')
    jumps.get_by_role('button', name='Resources').click()
    references = page.get_by_role('button', name='References', exact=True)
    reference_dialog = page.get_by_role('dialog', name='References')
    expect(reference_dialog.get_by_role('button', name='Close')).to_be_focused()
    trigger = reference_dialog.get_by_role('button', name=re.compile(r'Compare with.*UK-1977'))
    trigger.click()
    dialog = page.get_by_role('dialog', name='Compare pressings')
    expect(dialog.get_by_role('button', name='Close')).to_be_focused()
    expect(dialog.get_by_role('row', name=re.compile(r'Disc size.*Not listed.*7\u2033'))).to_be_visible()
    expect(dialog.get_by_role('row', name=re.compile(r'Catalogue no\..*UK-1977'))).to_be_visible()
    assert dialog.evaluate('(e) => e.scrollWidth <= e.clientWidth')
    page.keyboard.press('Escape')
    expect(dialog).not_to_be_visible()
    expect(reference_dialog).to_be_visible()
    expect(trigger).to_be_focused()
    trigger.click()
    dialog.get_by_role('button', name='Close').click()
    expect(trigger).to_be_focused()
    page.keyboard.press('Escape')
    expect(reference_dialog).not_to_be_visible()
    expect(jumps.get_by_role('button', name='Resources')).to_be_focused()
    expect(references).to_be_visible()
    expect(page).to_have_url(f"{base}/releases/{pick['_id']}")
    page.close()
    passed('UX-10', 'mobile shortcuts and pressing comparison at 320 px; Escape and Close dismiss only the inner dialog and return focus')

    page = browser_page(browser, viewport={'width': 1280, 'height': 650})
    page.goto(f"{base}/releases/{pick['_id']}")
    market = page.get_by_role('region', name='Release market', exact=True)
    made = page.get_by_role('region', name='Pressed in')
    expect(market.get_by_role('img')).to_have_attribute('src', 'https://flagcdn.com/us.svg')
    expect(made.get_by_text('United States', exact=True)).to_be_visible()
    expect(made.get_by_role('link', name=re.compile('Santa Maria'))).to_have_attribute('href', re.compile(r'/37006$'))
    flag_fixtures = db.releases.insert_many([{'country': label, 'title': 'Flag check ' + label, 'artists': [],
        'genres': [], 'styles': [], 'formats': [], 'labels': [], 'tracks': []} for label in
        ('Hong Kong', 'Macau', 'Taiwan', 'UK & Europe')]).inserted_ids
    for label, fid in zip(('Hong Kong', 'Macau', 'Taiwan', 'UK & Europe'), flag_fixtures):
        page.goto(f'{base}/releases/{fid}')
        expect(market.get_by_text(label, exact=True)).to_be_visible()
        expect(made.get_by_text('Not documented')).to_be_visible()
        browse = page.get_by_role('link', name='Browse this market')
        assert parse_qs(urlsplit(browse.get_attribute('href')).query)['country'] == [label]
        if label == 'UK & Europe':
            expect(market.get_by_role('img')).to_have_count(0)
            expect(market.get_by_role('button', name='View market map')).to_have_count(0)
            buttons = page.locator('.edition-resource-actions').get_by_role('button').or_(page.locator('.edition-resource-actions').get_by_role('link'))
            expect(buttons).to_have_count(4)
            assert buttons.evaluate_all('els => { const [a,b,c,d]=els.map(el=>el.getBoundingClientRect()); return a.x===c.x && b.x===d.x && a.y===b.y && c.y===d.y && new Set([a,b,c,d].map(box=>box.height)).size===1; }')
        else:
            expect(market.get_by_role('img')).to_have_attribute('src', 'https://flagcdn.com/cn.svg')
    page.route('https://flagcdn.com/*.svg', lambda route: route.abort())
    with page.expect_request('https://flagcdn.com/cn.svg'):
        page.goto(f'{base}/releases/{flag_fixtures[0]}')
    expect(market.get_by_role('img')).to_have_count(0)
    expect(market.get_by_text('Hong Kong', exact=True)).to_be_visible()
    market_style = 'https://tiles.openfreemap.org/styles/positron'
    pending_market_styles = []
    market_style_fixture = {'version': 8, 'sources': {},
        'layers': [{'id': 'background', 'type': 'background', 'paint': {'background-color': '#f4eedf'}}]}

    def delay_first_market_style(route):
        if not pending_market_styles:
            pending_market_styles.append(route)
        else:
            route.fulfill(headers={'Access-Control-Allow-Origin': '*'}, json=market_style_fixture)

    page.route(market_style, delay_first_market_style)
    page.set_viewport_size({'width': 1440, 'height': 900})
    for continent in ('Europe', 'Asia'):
        tracks = [{'_id': ObjectId(), 'title': f'Profile track {i}', 'position': f'{"A" if i <= 6 else "B"}{i if i <= 6 else i - 6}',
            'order': i, 'duration_seconds': None if continent == 'Asia' and i == 12 else 60, 'comments': []} for i in range(1, 13)]
        tracks[-1]['position'] = '12'
        fid = db.releases.insert_one({'country': continent, 'title': f'{continent} track profile fixture', 'year': 1980,
            'artists': [], 'genres': ['Rail profile genre'], 'styles': [], 'formats': [], 'labels': [], 'tracks': tracks}).inserted_id
        page.goto(f'{base}/releases/{fid}?tracks=2')
        summary = page.get_by_role('region', name='Edition summary')
        expect(summary.get_by_text('12:00' if continent == 'Europe' else '11/12 timed', exact=True)).to_be_visible()
        expect(summary.get_by_text('1 without a clear side')).to_be_visible()
        expect(summary.get_by_text('Side A 6')).to_be_visible()
        expect(summary.get_by_text('Side B 5')).to_be_visible()
        counts = page.get_by_role('region', name='Market in the archive')
        # Europe also contains the Bowie pick; Asia contains only this fixture.
        expect(counts.get_by_text('2 editions in Side A' if continent == 'Europe' else '1 edition in Side A')).to_be_in_viewport()
        genre = counts.get_by_role('link', name='Rail profile genre 1')
        expect(genre).to_be_in_viewport()
        assert parse_qs(urlsplit(genre.get_attribute('href')).query) == {'country': [continent], 'genre': ['Rail profile genre']}
        expect(market.get_by_role('img')).to_have_count(0)
        view_market = market.get_by_role('button', name='View market map')
        overview = page.get_by_role('dialog', name='Release market map')
        with page.expect_request(market_style):
            view_market.click()
        if continent == 'Europe':
            # Closing while the style is pending must dispose the mounted canvas.
            expect(overview.get_by_role('status')).to_have_text(re.compile('^Loading market map'))
            canvas_host = overview.locator('.market-canvas').element_handle()
            expect(overview.locator('canvas')).to_have_count(1)
            page.keyboard.press('Escape')
            expect(view_market).to_be_focused()
            assert canvas_host.evaluate("host => !host.isConnected && !host.querySelector('canvas')")
            pending_market_styles[0].abort()
            with page.expect_request(market_style):
                view_market.click()
        expect(overview.get_by_role('img', name=f'Continental overview of {continent}')).to_be_visible(timeout=12000)
        expect(overview.get_by_text('it does not show distribution coverage', exact=False)).to_be_visible()
        page.keyboard.press('Escape')
        expect(market.get_by_role('button', name='View market map')).to_be_focused()
    page.set_viewport_size({'width': 1280, 'height': 440})
    expect(page.get_by_role('region', name='Market in the archive')).to_have_count(0)
    expect(page.get_by_role('link', name='Find record shops')).to_be_in_viewport()
    page.set_viewport_size({'width': 320, 'height': 820})
    summary_toggle = page.locator('.narrow-profile summary')
    summary_toggle.click()
    expect(page.locator('.narrow-profile').get_by_text('11/12 timed')).to_be_visible()
    page.locator('.narrow-stats summary').click()
    expect(page.locator('.narrow-stats').get_by_role('link', name='Rail profile genre 1')).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.close()
    passed('UX-11', 'market preview cancels and disposes on close, reopens successfully; two continent maps, provenance, exact counts and whole-release track profile')


def shop_checks(browser, edition_url):
    page = browser_page(browser, viewport={'width': 390, 'height': 820})
    weather_endpoint = re.compile(r'^https://api\.open-meteo\.com/v1/forecast\?')
    city_style = 'https://tiles.openfreemap.org/styles/liberty'
    sent, searches, shops, pending_styles = [], [], [], []

    def cities(route):
        searches.append(parse_qs(urlsplit(route.request.url).query))
        assert 'authorization' not in route.request.headers
        route.fulfill(headers={'Access-Control-Allow-Origin': '*'}, json={'results': [
            {'id': 4089440, 'name': 'Shanghai', 'admin1': 'Alabama', 'country': 'United States',
             'latitude': 34.85, 'longitude': -87.09, 'timezone': 'America/Chicago'},
            {'id': 1796236, 'name': 'Shanghai', 'admin1': 'Shanghai Municipality', 'country': 'China',
             'latitude': 31.22, 'longitude': 121.46, 'timezone': 'Asia/Shanghai'},
        ]})

    def stores(route):
        shops.append(parse_qs(urlsplit(route.request.url).query)['data'][0])
        route.fulfill(headers={'Access-Control-Allow-Origin': '*'}, json={'elements': [
            {'type': 'node', 'id': 12, 'lat': 31.25, 'lon': 121.45, 'tags': {'name': 'Fixture Vinyl', 'shop': 'music', 'music': 'vinyl'}},
            {'type': 'node', 'id': 13, 'lat': 31.24, 'lon': 121.50, 'tags': {'name': 'A Record Shop With A Longer Name', 'shop': 'music'}},
            {'type': 'node', 'id': 14, 'lat': 31.23, 'lon': 121.40, 'tags': {'name': 'Third Shop', 'shop': 'music'}},
            {'type': 'node', 'id': 15, 'lat': 31.20, 'lon': 121.42, 'tags': {'name': 'Unopened Shop', 'shop': 'music'}},
        ]})

    def weather(route):
        sent.append(parse_qs(urlsplit(route.request.url).query))
        assert 'authorization' not in route.request.headers
        lat = sent[-1]['latitude'][0]
        if lat == '31.24' and sum(q['latitude'] == ['31.24'] for q in sent) == 1:
            route.fulfill(status=503, headers={'Access-Control-Allow-Origin': '*'}, json={})
            return
        route.fulfill(headers={'Access-Control-Allow-Origin': '*'}, json={'timezone_abbreviation': 'CST', 'current': {
            'time': '2026-12-02T10:15', 'temperature_2m': {'31.25': 12.5, '31.24': 13.2, '31.23': 11.4}[lat],
            'weather_code': 3, 'apparent_temperature': 10.2, 'precipitation': 0, 'wind_speed_10m': 12.4}})

    page.route(weather_endpoint, weather)
    page.route(city_style, lambda route: pending_styles.append(route))
    page.route(re.compile(r'^https://overpass-api\.de/api/interpreter\?'), stores)
    page.route(re.compile(r'^https://api\.frankfurter\.dev/v2/rates\?'), lambda route: route.fulfill(
        headers={'Access-Control-Allow-Origin': '*'}, json=[{'date': '2026-12-02', 'base': 'GBP', 'quote': 'CNY', 'rate': 8.5}]))
    page.route(re.compile(r'^https://geocoding-api\.open-meteo\.com/v1/search\?'), cities)
    page.goto(edition_url)
    launch = page.get_by_role('link', name='Find record shops')
    expect(launch).to_be_visible()
    assert not sent and not searches and not shops
    launch.click()
    expect(page).to_have_url(re.compile('/record-shops\\?edition='))
    finder = page.get_by_role('main')
    expect(finder.get_by_role('heading', name='Find record shops')).to_be_visible()
    expect(finder.get_by_role('heading', name='Start with a city')).to_be_visible()
    expect(finder.get_by_role('button', name='London')).to_be_visible()
    query = finder.get_by_label('City name')
    query.fill('Shanghai')
    assert not searches
    finder.get_by_role('button', name='Search cities').click()
    city = finder.get_by_label('Matching cities')
    go = finder.get_by_role('button', name='Find shops', exact=True)
    expect(go).to_be_disabled()
    with page.expect_request(city_style):
        city.select_option(label='Shanghai, Shanghai Municipality, China')
    assert len(searches) == 1 and searches[0]['name'] == ['Shanghai'] and 'countryCode' not in searches[0]
    assert not sent and not shops
    city_map = finder.get_by_role('region', name=re.compile(r'^City map.*Shanghai Municipality, China'))
    go.click()
    listing = finder.get_by_role('list', name='Recorded-music shops')
    expect(listing.get_by_role('listitem')).to_have_count(4)
    expect(listing.get_by_role('link', name='View map location: Fixture Vinyl')).to_have_attribute('href', 'https://www.openstreetmap.org/node/12')
    expect(listing.get_by_text('Vinyl tagged', exact=True)).to_be_visible()
    assert not sent and len(shops) == 1 and '31.22000,121.46000' in shops[0]
    locate = listing.get_by_role('button', name='Locate on map: Fixture Vinyl')
    locate.click()
    expect(city_map.get_by_role('status')).to_have_text(re.compile('^Loading city map'))
    # Shops can arrive before the map. Locate should run once the user's pin exists.
    pending_styles.pop().fulfill(headers={'Access-Control-Allow-Origin': '*'}, json={
        'version': 8, 'sources': {}, 'layers': [
            {'id': 'background', 'type': 'background', 'paint': {'background-color': '#f4eedf'}},
        ],
    })
    pin = city_map.get_by_role('button', name='Select map shop: Fixture Vinyl')
    expect(pin).to_be_focused()
    expect(pin).to_have_attribute('aria-current', 'true')
    city_map.get_by_role('button', name='Zoom in').click()
    city_map.get_by_role('button', name='Recenter').click()
    pin.click()
    expect(listing.get_by_role('listitem').first).to_be_focused()
    locate.click()
    expect(pin).to_be_focused()
    pin.click()
    expect(listing.get_by_role('listitem').first).to_be_focused()
    names = ['Fixture Vinyl', 'A Record Shop With A Longer Name', 'Third Shop']
    for name in names:
        listing.get_by_role('button', name='Weather at ' + name, exact=True).click()
    weather_regions = [listing.get_by_role('region', name='Current weather at ' + name, exact=True) for name in names]
    expect(weather_regions[0].get_by_text('12.5 °C', exact=True)).to_be_visible()
    expect(weather_regions[2].get_by_text('11.4 °C', exact=True)).to_be_visible()
    weather_regions[1].get_by_role('button', name='Retry weather').click()
    expect(weather_regions[1].get_by_text('13.2 °C', exact=True)).to_be_visible()
    for region in weather_regions:
        expect(region.get_by_text('0 mm', exact=True)).to_be_visible()
    assert len(sent) == 4 and sent[0]['latitude'] == ['31.25'] and sent[0]['longitude'] == ['121.45']
    finder.get_by_role('button', name='Map', exact=True).click()
    expect(city_map).to_be_visible()
    finder.get_by_role('button', name=re.compile('^Shops')).click()
    for region in weather_regions:
        expect(region).to_be_visible()
    listing.get_by_role('button', name='Hide weather at Fixture Vinyl').click()
    expect(weather_regions[0]).to_have_count(0)
    expect(weather_regions[1]).to_be_visible()
    listing.get_by_role('button', name='Weather at Fixture Vinyl').click()
    expect(weather_regions[0]).to_be_visible()
    assert len(sent) == 4
    assert finder.evaluate('(e) => e.scrollWidth <= e.clientWidth')
    page.set_viewport_size({'width': 1440, 'height': 900})
    expect(city_map).to_be_visible()
    expect(listing).to_be_visible()
    assert listing.bounding_box()['x'] > city_map.bounding_box()['x']
    assert listing.evaluate('el => [...el.querySelectorAll(".shop-actions")].every(row => new Set([...row.children].map(c => c.getBoundingClientRect().height)).size === 1)')
    page.locator('main').evaluate('(el) => el.scrollTop = 0')
    page.screenshot(path='submission/CW2/evidence/side-a-shop-finder-comparison.png')
    page.get_by_role('link', name='Back to edition').click()
    expect(launch).to_be_visible()
    page.get_by_role('button', name='Convert currency').click()
    exchange = page.get_by_role('dialog', name='Convert currency')
    exchange.get_by_label('Amount').fill('20')
    exchange.get_by_label('From', exact=True).select_option('GBP')
    exchange.get_by_label('To', exact=True).select_option('CNY')
    exchange.get_by_role('button', name='Convert', exact=True).click()
    expect(exchange.get_by_text('CNY170.00', exact=False)).to_be_visible()
    reference_date = exchange.get_by_text('Reference rate dated 2026-12-02')
    expect(reference_date).to_be_visible()
    exchange.get_by_label('Amount').fill('30')
    expect(reference_date).to_have_count(0)
    exchange.get_by_role('button', name='Convert', exact=True).click()
    expect(exchange.get_by_text('CNY255.00', exact=False)).to_be_visible()
    page.keyboard.press('Escape')
    page.get_by_role('button', name='Convert currency').click()
    expect(exchange.get_by_label('Amount')).to_have_value('25')
    expect(reference_date).to_have_count(0)
    page.close()
    passed('UX-12', 'slow and repeat Locate; aligned map and list; independent weather and retry; dated currency conversion resets on edit and reopen')


def external_resource_checks(browser, base, pressing_id, featured_id):
    edition_url = f'{base}/releases/{pressing_id}'
    page = browser_page(browser, viewport={'width': 320, 'height': 820})
    article_calls = []
    page.on('request', lambda request: article_calls.append(request.url) if 'generator=search' in request.url else None)
    page.goto(edition_url)
    references = page.get_by_role('button', name='References', exact=True)
    references.click()
    reference_dialog = page.get_by_role('dialog', name='References')
    search = reference_dialog.get_by_role('button', name='Search Wikipedia')
    search.click()
    modal = page.get_by_role('dialog', name='Search Wikipedia')
    query = modal.get_by_label('Release title or artist')
    expect(query).to_be_focused()
    expect(query).to_have_value('Bitches Brew Miles Davis')
    assert not article_calls
    query.fill('Discovery Daft Punk')
    assert not article_calls
    query.press('Enter')
    link = modal.get_by_role('list', name='Wikipedia articles').get_by_role('link', name='Discovery (Daft Punk album)')
    expect(link).to_have_attribute('href', 'https://en.wikipedia.org/wiki/Discovery_(Daft_Punk_album)')
    assert len(article_calls) == 1
    query.fill('No matching album')
    query.press('Enter')
    expect(modal.get_by_text('No Wikipedia articles found.', exact=False)).to_be_visible()
    page.keyboard.press('Escape')
    expect(modal).not_to_be_visible()
    expect(reference_dialog).to_be_visible()
    expect(search).to_be_focused()
    search.click()
    expect(query).to_be_focused()
    expect(query).to_have_value('Bitches Brew Miles Davis')
    expect(modal.get_by_text('No Wikipedia articles found.', exact=False)).to_have_count(0)
    assert len(article_calls) == 2
    modal.get_by_role('button', name='Close').click()
    expect(search).to_be_focused()
    page.keyboard.press('Escape')
    expect(reference_dialog).not_to_be_visible()
    expect(references).to_be_focused()
    page.close()
    passed('UX-13', 'Wikipedia autofocus and submit-only search; Escape and Close restore nested focus; reopening resets the query and results')

    page = browser_page(browser, viewport={'width': 1440, 'height': 900})
    page.route(re.compile(r'/api/v1/artwork/status$'), lambda route: route.fulfill(json={'data': {'enabled': True}}))
    asset = 'https://i.discogs.com/mock-cover.jpg'
    primary = {'image_url': asset, 'thumbnail_url': asset, 'source_url': 'https://www.discogs.com/release/37006'}
    page.route(re.compile(r'/api/v1/releases/[a-f0-9]{24}/artwork$'), lambda route: route.fulfill(json={
        'data': primary if f'/{pressing_id}/' in route.request.url else
        {**primary, 'source_url': 'https://www.discogs.com/release/111692'} if f'/{featured_id}/' in route.request.url else None}))
    page.route(asset, lambda route: route.fulfill(content_type='image/svg+xml',
        body='<svg xmlns="http://www.w3.org/2000/svg" width="150" height="150"><rect width="150" height="150" fill="#333"/></svg>'))
    page.goto(base + '/releases?q=Bitches+Brew')
    catalogue = page.get_by_role('region', name='Release editions')
    cover = catalogue.get_by_role('img', name='Discogs cover for Bitches Brew', exact=True)
    expect(cover).to_be_visible()
    expect(catalogue.get_by_role('link', name='View original Discogs release: Bitches Brew', exact=True)).to_have_attribute('href', 'https://www.discogs.com/release/37006')
    expect(page.get_by_role('article', name='Featured edition').get_by_role('img')).to_be_visible()
    page.goto(edition_url)
    expect(page.get_by_role('img', name='Discogs cover for Bitches Brew', exact=True)).to_be_visible()
    page.route(asset, lambda route: route.abort())
    page.reload()
    expect(page.get_by_role('heading', name='Bitches Brew', exact=True, level=1)).to_be_visible()
    expect(page.get_by_role('img', name='Discogs cover for Bitches Brew', exact=True)).to_have_count(0)
    page.close()
    passed('UX-14', 'primary Discogs covers and original links appear in catalogue, featured and detail views; failed artwork leaves readable text')


def library_checks(base, owner, other, release_url, discussion_url, password, db):
    pick_id = db.releases.insert_one({'_id': ObjectId('490c5702e5f64e2ba502e5fa'), 'title': 'Heart Of Glass',
        'artists': [{'name': 'Blondie'}], 'year': 1979, 'country': 'UK', 'genres': ['Rock'],
        'styles': [], 'formats': [], 'labels': [], 'tracks': []}).inserted_id
    db.releases.update_one({'_id': ObjectId(urlsplit(release_url).path.rsplit('/', 1)[-1])}, {'$push': {'tracks': {
        '_id': ObjectId(), 'title': 'Library encore', 'position': 'A2', 'order': 100, 'comments': []}}})
    guest = owner.context.browser.new_page()
    guest.goto(base + '/library')
    expect(guest).to_have_url(base + '/releases')
    guest.goto(release_url)
    expect(guest.get_by_role('heading', name='Side A revised fixture', exact=True)).to_be_visible()
    expect(guest.get_by_role('button', name='Add to list: Groove Revised')).to_have_count(0)
    guest.goto(base + '/releases')
    guest_library = guest.get_by_role('region', name='My Library')
    expect(guest_library.get_by_text('Save your favorite editions')).to_be_visible()
    expect(guest_library.get_by_role('button', name='Manage library')).to_be_disabled()
    guest_library.get_by_role('button', name='Recently viewed').click()
    expect(guest_library.get_by_role('link', name='Side A revised fixture')).to_have_count(1)
    guest.reload()
    guest_library.get_by_role('button', name='Recently viewed').click()
    expect(guest_library.get_by_role('link', name='Side A revised fixture')).to_have_count(1)
    assert guest.request.get(base + '/api/v1/library').status == 401
    guest.close()

    owner.goto(release_url)
    owner.get_by_role('button', name='Sign in to save').click()
    authenticate(owner, 'first_member', password)
    results_url = base + '/releases?q=Side+A+revised+fixture'
    owner.goto(results_url)
    library = owner.get_by_role('region', name='My Library')
    favorite = owner.get_by_role('button', name='Favorite: Side A revised fixture')
    favorite.click()
    expect(favorite).to_have_attribute('aria-pressed', 'true')
    preview = library.get_by_role('link', name='Side A revised fixture')
    expect(preview).to_be_in_viewport()
    full_height = library.bounding_box()['height']
    list_start = owner.locator('.library-scroll').bounding_box()['y']
    tabs = library.get_by_role('group', name='Library preview').get_by_role('button')
    expect(tabs).to_have_count(3)
    tab_boxes = [button.bounding_box() for button in tabs.all()]
    assert max(box['width'] for box in tab_boxes) - min(box['width'] for box in tab_boxes) <= 1
    assert len({(box['y'], box['height']) for box in tab_boxes}) == 1
    library.get_by_role('button', name='Playlists', exact=True).click()
    expect(library.get_by_text('No playlists yet', exact=True)).to_be_visible()
    assert library.bounding_box()['height'] == full_height and owner.locator('.library-scroll').bounding_box()['y'] == list_start
    library.get_by_role('button', name='Favorites', exact=True).click()
    manager = owner.get_by_role('dialog', name='My Library')
    library.get_by_role('button', name='Manage library').click()
    search = manager.get_by_label('Search saved editions')
    search.fill('no matches')
    expect(manager.get_by_text('No saved editions match')).to_be_visible()
    search.fill('revised')
    expect(manager.get_by_role('link', name='Side A revised fixture')).to_be_visible()
    manager.get_by_role('button', name='Playlists', exact=True).click()
    lists = manager.get_by_role('region', name='Private playlists')
    lists.get_by_role('button', name='New list').click()
    lists.get_by_label('New list name').fill('Evening set')
    with owner.expect_response(lambda r: r.url.endswith('/library/track-lists') and r.request.method == 'POST') as created:
        owner.get_by_role('button', name='Create list').click()
    assert created.value.status == 201
    list_id = created.value.json()['data']['id']
    expect(lists.get_by_role('option', name='Evening set')).to_have_count(1)

    owner.keyboard.press('Escape')
    expect(library.get_by_role('button', name='Manage library')).to_be_focused()
    preview.click()
    actions = owner.get_by_role('group', name='Edition actions')
    expect(actions.get_by_role('button', name='Saved to library')).to_have_attribute('aria-pressed', 'true')
    expect(owner.get_by_role('complementary', name='Edition file').get_by_role('button', name='Saved to library')).to_have_count(0)
    picker = owner.get_by_role('dialog', name='Add to playlist')
    buttons = owner.locator('.track-playlist-button')
    expect(buttons).to_have_count(2)
    assert buttons.evaluate_all('buttons => new Set(buttons.map(el => el.getBoundingClientRect().x)).size === 1 && new Set(buttons.map(el => el.getBoundingClientRect().width)).size === 1')
    for title in ('Groove Revised', 'Library encore'):
        button = owner.get_by_role('button', name='Add to list: ' + title)
        button.click()
        picker.get_by_role('button', name='Add track to list').click()
        expect(picker).not_to_be_visible()
        expect(button).to_be_focused()
    expect(owner).to_have_url(release_url)
    owner.goto(discussion_url)
    owner.get_by_role('button', name='Add to list: Groove Revised').click()
    expect(picker.get_by_role('button', name='Already added')).to_be_disabled()
    owner.keyboard.press('Escape')
    owner.get_by_role('button', name='Sign out').click()
    owner.goto(results_url)
    expect(library.get_by_text('Save your favorite editions')).to_be_visible()
    guest_geometry = owner.locator('.home-library, .preview-tabs .btn, .library-scroll, app-record-crate').evaluate_all('nodes => nodes.map(node => node.getBoundingClientRect().toJSON())')
    library.get_by_role('button', name='Sign in', exact=True).click()
    authenticate(owner, 'first_member', password)
    expect(owner).to_have_url(re.compile(r'/releases\?q=Side(?:\+|%20)A'))
    expect(preview).to_be_visible()
    signed_geometry = owner.locator('.home-library, .preview-tabs .btn, .library-scroll, app-record-crate').evaluate_all('nodes => nodes.map(node => node.getBoundingClientRect().toJSON())')
    assert signed_geometry == guest_geometry
    library.get_by_role('button', name='Recently viewed').click()
    expect(library.get_by_role('link', name='Side A revised fixture')).to_be_visible()
    library.get_by_role('button', name='Favorites', exact=True).click()
    expect(preview).to_be_visible()
    library.get_by_role('button', name=re.compile(r'^Playlists')).click()
    tracks = library.get_by_role('list', name='Playlist preview tracks')
    expect(tracks.get_by_role('link', name='Groove Revised')).to_have_attribute('href', urlsplit(discussion_url).path)
    expect(tracks.get_by_role('link', name='Library encore')).to_be_visible()
    owner.set_viewport_size({'width': 1440, 'height': 900})
    pick = owner.get_by_role('article', name='Featured edition')
    expect(pick).to_be_in_viewport()
    owner.screenshot(path='submission/CW2/evidence/side-a-home-library.png')
    owner.set_viewport_size({'width': 1280, 'height': 650})
    crate = owner.get_by_role('region', name='The listening crate')
    crate.get_by_role('tab', name='Market').click()
    market = crate.get_by_role('tabpanel', name='Market')
    expect(market.get_by_role('link', name='Find record shops')).to_be_visible()
    crate.get_by_role('tab', name='Links').click()
    links_pane = crate.get_by_role('tabpanel', name='Links')
    expect(links_pane).to_have_css('scrollbar-width', 'none')
    expect(links_pane.get_by_role('link', name='More by this artist')).to_be_visible()
    expect(owner.get_by_role('dialog')).to_have_count(0)
    crate.get_by_role('tab', name='Picks').click()
    expect(pick).to_be_in_viewport()
    library.get_by_role('button', name='Manage library').click()
    expect(lists.get_by_role('link', name='Library encore')).to_be_visible()
    passed('LIB-01', 'signed-in catalogue saves and searches favorites, previews multiple playlist tracks, and keeps the private collection after re-login')

    other.goto(results_url)
    empty_library = other.get_by_role('region', name='My Library')
    empty_text = empty_library.locator('.library-empty')
    empty_scroll = empty_library.locator('.library-scroll')
    expect(empty_text).to_contain_text('No favorites yet')
    expect(empty_scroll).to_have_css('border-top-width', '1px')
    empty_box = empty_text.bounding_box()
    empty_library.get_by_role('button', name='Playlists', exact=True).click()
    expect(empty_text).to_contain_text('No playlists yet')
    playlist_box = empty_text.bounding_box()
    assert (playlist_box['x'], playlist_box['y'], playlist_box['width']) == (empty_box['x'], empty_box['y'], empty_box['width'])
    empty_library.get_by_role('button', name='Favorites', exact=True).click()
    other.get_by_role('button', name='Manage library').click()
    expect(other.get_by_text('No favorites yet.', exact=True)).to_be_visible()
    other.get_by_role('dialog', name='My Library').get_by_role('button', name='Playlists', exact=True).click()
    expect(other.get_by_text('No track lists yet.')).to_be_visible()
    other_token = other.evaluate("sessionStorage.getItem('side-a.session')")
    list_url = base + f'/api/v1/library/track-lists/{list_id}'
    assert other.request.patch(list_url, data={'name': 'Not the owner'},
                               headers={'Authorization': f'Bearer {other_token}'}).status == 404
    owner.get_by_role('button', name='Rename', exact=True).click()
    owner.get_by_label('Rename list').fill('After Hours')
    owner.get_by_role('button', name='Save name').click()
    expect(lists.get_by_role('option', name='After Hours')).to_have_count(1)
    lists.get_by_role('button', name='Remove track: Groove Revised').click()
    expect(lists.get_by_role('link', name='Groove Revised')).to_have_count(0)
    lists.get_by_role('button', name='Delete list', exact=True).click()
    lists.get_by_role('button', name='Keep list').click()
    expect(lists.get_by_role('option', name='After Hours')).to_have_count(1)
    owner.get_by_role('button', name='Delete list', exact=True).click()
    owner.get_by_role('button', name='Confirm list deletion').click()
    expect(owner.get_by_text('No track lists yet.')).to_be_visible()
    manager.get_by_role('button', name='Favorites', exact=True).click()
    manager.get_by_role('button', name='Remove favorite: Side A revised fixture').click()
    expect(manager.get_by_text('No favorites yet.', exact=True)).to_be_visible()
    owner.keyboard.press('Escape')
    expect(favorite).to_have_attribute('aria-pressed', 'false')
    favorites = library.get_by_role('region', name='Browse favorites')
    library.get_by_role('button', name='Favorites', exact=True).click()
    owner_id = db.users.find_one({'username': 'first_member'})['_id']
    more = [ObjectId() for _ in range(12)]
    release_id = ObjectId(urlsplit(release_url).path.rsplit('/', 1)[-1])
    db.libraries.update_one({'_id': owner_id}, {'$set': {'favorites': more, 'track_lists': [{
        'id': ObjectId(), 'name': 'Long preview fixture',
        'tracks': [{'release_id': release_id, 'track_id': track_id} for track_id in more],
    }]}})
    owner.evaluate("entries => sessionStorage.setItem('side-a.recent-editions', JSON.stringify(entries))", [
        {'id': str(row), 'title': f'Recent fixture {i}', 'year': None, 'country': None}
        for i, row in enumerate(more, start=1)
    ])
    owner.reload()
    owner.set_viewport_size({'width': 1280, 'height': 536})
    for tab, region_name in [('Favorites', 'Browse favorites'), ('Playlists', 'Browse playlist tracks'),
                             ('Recently viewed', 'Recently viewed editions')]:
        library.get_by_role('button', name=tab, exact=True).click()
        region = library.get_by_role('region', name=region_name)
        entries = region.get_by_role('listitem')
        expect(entries).to_have_count(12)
        expect(region).to_have_css('scrollbar-width', 'none')
        expect(entries.last).not_to_be_in_viewport()
        assert region.evaluate('(el) => el.scrollTop') == 0
        if tab == 'Favorites':
            region.hover()
            owner.mouse.wheel(0, 900)
        else:
            region.press('End')
        expect(entries.last).to_be_in_viewport(ratio=.98)
        assert owner.locator('.crate-panel').evaluate('(el) => el.scrollTop') == 0
    owner.set_viewport_size({'width': 1280, 'height': 440})
    library.get_by_role('button', name='Favorites', exact=True).click()
    library.get_by_role('button', name='Manage library').click()
    expect(manager).to_have_css('scrollbar-width', 'none')
    saved_entries = manager.get_by_role('list', name='Saved editions').get_by_role('listitem')
    expect(saved_entries).to_have_count(12)
    last_saved = saved_entries.last
    expect(last_saved).not_to_be_in_viewport()
    last_saved.scroll_into_view_if_needed()
    expect(last_saved).to_be_in_viewport(ratio=1)
    owner.keyboard.press('Escape')
    db.libraries.update_one({'_id': owner_id}, {'$set': {'favorites': [], 'track_lists': []}})
    owner.evaluate("sessionStorage.removeItem('side-a.recent-editions')")
    owner.reload()
    owner.set_viewport_size({'width': 1280, 'height': 440})
    expect(owner.locator('.crate-panel')).to_have_css('overflow-y', 'clip')
    expect(library.get_by_role('button', name='Manage library')).to_be_in_viewport()
    owner.set_viewport_size({'width': 320, 'height': 850})
    assert owner.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    library.get_by_role('button', name='Show library').click()
    assert library.bounding_box()['y'] < owner.locator('.results').bounding_box()['y']
    library.get_by_role('button', name='Manage library').click()
    assert manager.evaluate('(el) => el.scrollWidth <= el.clientWidth')
    owner.keyboard.press('Escape')
    owner.set_viewport_size({'width': 1280, 'height': 720})
    db.releases.delete_one({'_id': pick_id})
    passed('LIB-02', 'owner-scoped management, all three preview lists and Manage scroll without visible bars, and mobile library fits at 320 px')


def browser_checks(base, admin_password, db):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True, args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
        admin = browser_page(browser)
        visitor = browser_page(browser)
        second_member = browser_page(browser)
        errors = []
        for page in (admin, visitor, second_member):
            page.on('pageerror', lambda error: errors.append(str(error)))

        editor = '/admin/releases/new'
        visitor.goto(base + editor)
        expect(visitor).to_have_url(re.compile('/releases\\?account=login&next='))
        visitor.get_by_role('dialog', name='Sign in').get_by_role('button', name='Create an account').click()
        member_password = secrets.token_urlsafe(18)
        authenticate(visitor, 'first_member', member_password, register=True)
        expect(visitor.get_by_role('heading', name='Administrator access required')).to_be_visible()
        expect(visitor.get_by_role('link', name='Add release')).to_have_count(0)
        passed('LIVE-01', 'guest redirected; registered listener cannot access an admin route')

        admin.goto(base + editor)
        authenticate(admin, 'smoke_admin', admin_password)
        expect(admin.get_by_role('heading', name='Add release')).to_be_visible()
        admin.get_by_role('button', name='Create release').click()
        expect(admin.get_by_text('Enter a nonblank release title.')).to_be_visible()
        admin.get_by_label('Release title (required)').fill('Side A browser fixture')
        admin.get_by_label('Artist 1 name (required)').fill('Smoke Artist')
        admin.get_by_role('button', name='Add artist').click()
        admin.get_by_label('Artist 2 name (required)').fill('Guest Artist')
        admin.get_by_label('Country', exact=True).fill('US')
        admin.get_by_label('Release year').fill('2024')
        admin.get_by_label('Release date').fill('2025-02-28')
        admin.get_by_role('button', name='Create release').click()
        expect(admin.get_by_text('Enter a valid date', exact=False)).to_be_visible()
        admin.get_by_label('Release date').fill('2024-02-29')
        admin.get_by_role('button', name='Add label').click()
        admin.get_by_label('Label 1 name (required)').fill('Smoke Label')
        admin.get_by_label('Catalogue number').fill('SA-1')
        admin.get_by_role('button', name='Create release').click()
        expect(admin.get_by_role('heading', name='Side A browser fixture')).to_be_visible()
        release_url = admin.url
        rid = ObjectId(release_url.split('/')[-1])
        expect(admin.get_by_text('Smoke Label · SA-1')).to_be_visible()
        assert db.releases.find_one({'_id': rid})['artists'][1]['name'] == 'Guest Artist'
        passed('LIVE-02', 'dynamic release form validates fields and saves nested metadata with POST')

        admin.get_by_role('link', name='Add track').click()
        admin.get_by_label('Track title (required)').fill('Groove One')
        admin.get_by_label('Position (required)').fill('A1')
        admin.get_by_label('Duration in seconds').fill('95')
        admin.get_by_role('button', name='Create track').click()
        expect(admin.get_by_role('link', name='Groove One', exact=True)).to_be_visible()
        admin.get_by_role('link', name='Edit track: Groove One').click()
        admin.get_by_label('Track title (required)').fill('Groove Revised')
        admin.get_by_role('button', name='Save track').click()
        expect(admin.get_by_role('link', name='Groove Revised', exact=True)).to_be_visible()
        expect(admin.get_by_role('cell', name='1:35', exact=True)).to_be_visible()
        admin.get_by_role('link', name='Groove Revised', exact=True).click()
        expect(admin.get_by_role('heading', name='Groove Revised')).to_be_visible()
        discussion_url = admin.url
        passed('LIVE-03', 'admin creates and edits a track; track discussion is reachable')

        visitor.goto(discussion_url)
        visitor.get_by_label('Write a comment').fill('First listener comment')
        visitor.get_by_role('button', name='Post comment').click()
        expect(visitor.get_by_text('First listener comment')).to_be_visible()
        visitor.get_by_role('button', name='Edit comment').click()
        visitor.get_by_label('Edit comment').fill('First listener revised')
        visitor.get_by_role('button', name='Save comment').click()
        expect(visitor.get_by_text('First listener revised')).to_be_visible()
        second_member.goto(base + '/register')
        authenticate(second_member, 'other_member', secrets.token_urlsafe(18), register=True)
        second_member.goto(discussion_url)
        expect(second_member.get_by_text('First listener revised')).to_be_visible()
        expect(second_member.get_by_role('button', name='Edit comment')).to_have_count(0)
        expect(second_member.get_by_role('button', name='Delete comment')).to_have_count(0)
        passed('LIVE-04', 'author can POST/PATCH; another listener can read but has no edit/delete controls')

        admin.goto(release_url)
        admin.get_by_role('link', name='Edit release').click()
        admin.get_by_label('Release title (required)').fill('Side A revised fixture')
        with admin.expect_response(lambda response: response.request.method == 'PUT' and response.status == 200) as put:
            admin.get_by_role('button', name='Save release').click()
        assert set(put.value.request.post_data_json) == {'title', 'artists', 'year', 'released', 'country', 'formats', 'genres', 'styles', 'labels'}
        expect(admin.get_by_role('heading', name='Side A revised fixture')).to_be_visible()
        admin.get_by_role('link', name='Groove Revised', exact=True).click()
        expect(admin.get_by_text('First listener revised')).to_be_visible()
        admin.get_by_role('button', name='Delete comment').click()
        admin.get_by_role('button', name='Keep comment').click()
        expect(admin.get_by_text('First listener revised')).to_be_visible()
        admin.get_by_role('button', name='Delete comment').click()
        admin.get_by_role('button', name='Confirm comment deletion').click()
        expect(admin.get_by_text('Comment deleted.')).to_be_visible()
        expect(admin.get_by_text('First listener revised')).to_have_count(0)
        passed('LIVE-05', 'nine-field PUT preserves children; admin can cancel or confirm moderation')

        visitor.reload()
        visitor.get_by_label('Write a comment').fill('Remove this via author')
        visitor.get_by_role('button', name='Post comment').click()
        expect(visitor.get_by_text('Remove this via author')).to_be_visible()
        visitor.get_by_role('button', name='Delete comment').click()
        visitor.get_by_role('button', name='Confirm comment deletion').click()
        expect(visitor.get_by_text('Comment deleted.')).to_be_visible()
        with visitor.expect_response(lambda response: response.url.endswith('/auth/logout') and response.status == 200):
            visitor.get_by_role('button', name='Sign out').click()
        expect(visitor.get_by_text('to post and manage your own comments.')).to_be_visible()
        visitor.reload()
        expect(visitor.get_by_text('to post and manage your own comments.')).to_be_visible()
        passed('LIVE-06', 'author deletes their own comment; reload verifies session restores before logout and stays signed out after')

        library_checks(base, visitor, second_member, release_url, discussion_url, member_password, db)
        featured_id = catalogue_checks(browser, base, release_url, discussion_url, db)
        edition_discussion_checks(browser, base, release_url, discussion_url, db)
        pressing = db.releases.find_one({'discogs_release_id': 37006})
        pressing_and_market_checks(browser, base, db, pressing)
        shop_checks(browser, f"{base}/releases/{pressing['_id']}")
        external_resource_checks(browser, base, pressing['_id'], featured_id)
        admin.goto(release_url)
        admin.get_by_role('link', name='Edit track: Groove Revised').click()
        admin.get_by_role('button', name='Delete track').click()
        admin.get_by_role('button', name='Confirm track deletion').click()
        expect(admin.get_by_text('Track deleted.')).to_be_visible()
        expect(admin.get_by_role('link', name='Groove Revised', exact=True)).to_have_count(0)
        admin.get_by_role('button', name='Delete release').click()
        admin.get_by_role('button', name='Confirm release deletion').click()
        expect(admin.get_by_text('Release deleted.')).to_be_visible()
        assert db.releases.find_one({'_id': rid}) is None
        assert not errors, errors
        passed('LIVE-07', 'admin deletes the track and release; no uncaught browser errors')
        browser.close()


def main():
    root = Path(__file__).resolve().parents[1]
    client = MongoClient(serverSelectionTimeoutMS=3000)
    name = 'cw1_vinyl_cw2_smoke_' + uuid.uuid4().hex
    if name in client.list_database_names():
        raise RuntimeError('Refusing to reuse a database')
    db = client[name]
    backend = front = None
    with tempfile.TemporaryFile(mode='w+b') as log, tempfile.TemporaryDirectory(prefix='side-a-proxy-') as config_dir:
        try:
            password = secrets.token_urlsafe(18)
            db.users.insert_one({'username': 'smoke_admin', 'role': 'admin', 'is_demo': False,
                                 'password_hash': bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()})
            backend = make_server('127.0.0.1', 0, create_app({'JWT_SECRET': secrets.token_hex(32)}, db=db), threaded=True)
            threading.Thread(target=backend.serve_forever, daemon=True).start()
            proxy = Path(config_dir) / 'proxy.conf.json'
            proxy.write_text(json.dumps({'/api/**': {'target': f'http://127.0.0.1:{backend.server_port}', 'secure': False}}), encoding='utf-8')
            with socket.socket() as listener:
                listener.bind(('127.0.0.1', 0))
                port = listener.getsockname()[1]
            base = f'http://127.0.0.1:{port}'
            front = subprocess.Popen(['node', './node_modules/@angular/cli/bin/ng.js', 'serve', '--proxy-config', str(proxy),
                                      '--host', '127.0.0.1', '--port', str(port)], cwd=root / 'frontend', stdout=log, stderr=subprocess.STDOUT)
            for _ in range(60):
                if front.poll() is not None:
                    raise RuntimeError('Angular development server exited')
                try:
                    with urlopen(base + '/api/v1/health', timeout=1) as response:
                        if response.status == 200 and b'connected' in response.read():
                            break
                except (URLError, TimeoutError):
                    pass
                time.sleep(.4)
            else:
                raise RuntimeError('Angular dev proxy did not reach Flask')
            browser_checks(base, password, db)
        except BaseException:
            log.seek(0)
            excerpt = log.read().decode(errors='replace')[-2000:]
            print(excerpt.encode('ascii', errors='backslashreplace').decode('ascii'), flush=True)
            raise
        finally:
            if front is not None:
                front.terminate()
                try:
                    front.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    front.kill()
                    front.wait(timeout=10)
            if backend is not None:
                backend.shutdown()
                backend.server_close()
            client.drop_database(name)
            client.close()


if __name__ == '__main__':
    main()
