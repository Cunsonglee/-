import requests
import cloudscraper
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
import json
import re
import time
import os
import html as html_module

# List of websites to scrape
websites = [
    "https://www.buch-dein-visum.de/en/news",
    "https://visasnews.com/en/africa-news/",
    "https://visasnews.com/en/america-news/",
    "https://visasnews.com/en/asia-news/",
    "https://visasnews.com/en/europe-news/",
    "https://visasnews.com/en/oceania-news/",
    "https://visasnews.com/en/travel-news/",
    "https://www.visamundi.co/en/blog/",
    "https://e.vnexpress.net/news/travel/visa",
    "https://atta.travel/news.html?sortBy=recent&topic_categories=visa",
    "https://visadone.com/news/",
    "https://www.bal.com/immigration-news/",
    "https://www.fragomen.com/insights/index.html?nt=news",
    "https://travelobiz.com/category/visas-passports/",
    "https://travel.economictimes.indiatimes.com/news/visas-and-passports",
    "https://www.business-standard.com/immigration",
    "https://www.egyptindependent.com/category/life_style/travel/"
]

# Month mapping
MONTHS = {
    'jan': 0, 'january': 0, 'jan.': 0, 'januar': 0,
    'feb': 1, 'february': 1, 'feb.': 1, 'februar': 1,
    'mar': 2, 'march': 2, 'märz': 2, 'mär': 2, 'maerz': 2, 'marz': 2, 'mar.': 2,
    'apr': 3, 'april': 3, 'apr.': 3,
    'may': 4, 'mai': 4,
    'jun': 5, 'june': 5, 'juni': 5,
    'jul': 6, 'july': 6, 'juli': 6,
    'aug': 7, 'august': 7,
    'sep': 8, 'sept': 8, 'september': 8, 'sept.': 8,
    'oct': 9, 'october': 9, 'okt': 9, 'oktober': 9,
    'nov': 10, 'november': 10,
    'dec': 11, 'december': 11, 'dez': 11, 'dezember': 11,
    'ene': 0, 'enero': 0,
    'febr': 1, 'febrero': 1,
    'marzo': 2,
    'abr': 3, 'abril': 3,
    'mayo': 4,
    'junio': 5,
    'julio': 6,
    'ago': 7, 'agosto': 7,
    'setiembre': 8, 'septiembre': 8,
    'octubre': 9,
    'noviembre': 10,
    'diciembre': 11
}

def normalize_date(dt):
    if not dt:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(tz=None).replace(tzinfo=None)
    return dt

def parse_relative_date(text):
    t = (text or '').strip().lower()
    now = datetime.now()
    if t in ('today', 'heute'):
        return safe_datetime(now.year, now.month, now.day)
    if t in ('yesterday', 'gestern'):
        y = now - timedelta(days=1)
        return safe_datetime(y.year, y.month, y.day)
    return None

def parse_day_month(text):
    t = re.sub(r'\s+', ' ', (text or '')).strip()
    m = re.match(r'^(\d{1,2})\s+([A-Za-zÀ-ÿ\.]+)$', t)
    if not m:
        return None
    day = int(m.group(1))
    mon_key = m.group(2).lower()
    month_idx = MONTHS.get(mon_key)
    if month_idx is None:
        return None
    year = infer_year(day, month_idx)
    return safe_datetime(year, month_idx + 1, day)

def parse_month_day_year(text):
    t = re.sub(r'\s+', ' ', (text or '')).strip()
    m = re.match(r'^([A-Za-zÀ-ÿ\.]+)\s+(\d{1,2}),\s*(\d{4})$', t)
    if not m:
        return None
    mon_key = m.group(1).lower()
    month_idx = MONTHS.get(mon_key)
    if month_idx is None:
        return None
    day = int(m.group(2))
    year = int(m.group(3))
    return safe_datetime(year, month_idx + 1, day)

def parse_day_month_year(text):
    t = re.sub(r'\s+', ' ', (text or '')).strip()
    m = re.match(r'^(\d{1,2})\s+([A-Za-zÀ-ÿ\.]+),?\s+(\d{4})$', t)
    if not m:
        return None
    day = int(m.group(1))
    mon_key = m.group(2).lower()
    month_idx = MONTHS.get(mon_key)
    if month_idx is None:
        return None
    year = int(m.group(3))
    return safe_datetime(year, month_idx + 1, day)

def parse_es_date(text):
    t = re.sub(r'\s+', ' ', (text or '')).strip()
    m = re.match(r'(\d{1,2})\s*(?:de\s*)?([A-Za-zÁÉÍÓÚÜáéíóúüñÑ\.]+)\s*(?:de\s*)?(\d{4})', t, re.IGNORECASE)
    if not m:
        return None
    day = int(m.group(1))
    mon_key = m.group(2).lower()
    month_idx = MONTHS.get(mon_key)
    year = int(m.group(3))
    if month_idx is None:
        return None
    return datetime(year, month_idx + 1, day)

def safe_datetime(year, month, day):
    try:
        return datetime(year, month, day)
    except Exception:
        return None

def infer_year(day, month_idx):
    now = datetime.now()
    assumed = safe_datetime(now.year, month_idx + 1, day)
    if not assumed:
        return now.year
    if assumed - now > timedelta(days=7):
        assumed = safe_datetime(now.year - 1, month_idx + 1, day)
    return assumed.year if assumed else now.year

from urllib.parse import urljoin, urlparse

def absolute_url(href, base):
    if not href:
        return href
    return urljoin(base, href)

def has_duplicate_path_segment(url):
    """检测形如 /a/b/a/b/xxx 这种路径前缀整段重复出现的坏链接。
    这是之前 absolute_url 手写拼接逻辑遗留下来的历史bug（buch-dein-visum 的
    /en/news/en/news/... 和 ET Travel 的 /news/visas-and-passports/news/visas-and-passports/...
    都是这个模式），用来清理 visa_data.json 里的僵尸数据。"""
    try:
        path = urlparse(url).path
    except Exception:
        return False
    parts = [p for p in path.split('/') if p]
    n = len(parts)
    for size in range(1, n // 2 + 1):
        if parts[:size] == parts[size:size * 2]:
            return True
    return False

def parse_bdv(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    nodes = soup.select('.blogItem')
    out = []
    for n in nodes:
        title_a = n.select_one('a.blogItem-title')
        date_small = n.select_one('.blogItem-footer small')
        if not title_a:
            continue
        title = title_a.get_text().strip()
        href = title_a.get('href')
        link = absolute_url(href, base_url)
        date_text = date_small.get_text().strip() if date_small else ''
        date = parse_relative_date(date_text) or parse_day_month(date_text)
        out.append({'title': title, 'link': link, 'date': date, 'date_text': date_text, 'source': 'buch-dein-visum'})
    return out

def parse_vn(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    out = []
    seen = set()

    def add_item(title, link, date, date_text=''):
        if not title or not link:
            return
        key = link.strip()
        if not key or key in seen:
            return
        seen.add(key)
        out.append({'title': title, 'link': link, 'date': date, 'date_text': date_text, 'source': 'visasnews'})

    slides = soup.select('.n2-ss-showcase-slides .n2-ss-slide')
    for slide in slides:
        a = slide.select_one('a[href]')
        href = a.get('href') if a else ''
        link = absolute_url(href, base_url)
        title = a.get_text().strip() if a else slide.get('data-title', '').strip()
        b = slide.select_one('p b, .n2-ss-item-content b')
        date_text = b.get_text().strip() if b else ''
        date = parse_month_day_year(date_text)
        add_item(title, link, date, date_text)

    posts = soup.select('article.post')
    for post in posts:
        a = post.select_one('h2.entry-title a[href]')
        if not a:
            continue

        title = a.get_text().strip()
        link = absolute_url(a.get('href'), base_url)
        date_text = ''
        date = None
        time_el = post.select_one('time.entry-date.published') or post.select_one('time.entry-date') or post.select_one('time')
        if time_el:
            date_text = time_el.get_text().strip()
            iso = time_el.get('datetime')
            if iso:
                try:
                    date = normalize_date(datetime.fromisoformat(iso.replace('Z', '+00:00')))
                except:
                    date = parse_month_day_year(date_text) or parse_day_month(date_text)
            else:
                date = parse_month_day_year(date_text) or parse_day_month(date_text)
        add_item(title, link, date, date_text)

    return out

def parse_vne(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    items = soup.select('.item-news, .item_news')
    out = []
    
    for n in items:
        a = n.select_one('h4.title_news_site a[href]')
        if not a:
            continue
        
        title = a.get_text().strip()
        link = absolute_url(a.get('href'), base_url)
        
        t = n.select_one('.timer_post')
        date = None
        date_text = ''
        
        if t:
            raw = t.get_text().strip()
            m = re.search(r'([A-Za-z]+\s+\d{1,2},\s*\d{4})', raw)
            if m:
                date_text = m.group(1)
                date = parse_month_day_year(date_text)
        
        if not date:
            try:
                headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
                inner_res = requests.get(link, headers=headers, timeout=15)
                
                if inner_res.status_code == 200:
                    inner_soup = BeautifulSoup(inner_res.text, 'html.parser')
                    target_el = (inner_soup.select_one('.author') or 
                                 inner_soup.select_one('span.date') or 
                                 inner_soup.select_one('.date') or 
                                 inner_soup.select_one('.time-detail'))
                    
                    if target_el:
                        full_text = target_el.get_text(separator=' ').strip()
                        m_inner = re.search(r'([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})', full_text)
                        if m_inner:
                            date_text = f"{m_inner.group(1)} {m_inner.group(2)}, {m_inner.group(3)}"
                            date = parse_month_day_year(date_text)
                            
                    if not date:
                        m_global = re.search(r'([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})\s*\|\s*\d{1,2}:\d{2}', inner_res.text)
                        if m_global:
                            date_text = f"{m_global.group(1)} {m_global.group(2)}, {m_global.group(3)}"
                            date = parse_month_day_year(date_text)
                            
                    if not date:
                        meta_tags = [
                            inner_soup.select_one('meta[name="pubdate"]'),
                            inner_soup.select_one('meta[itemprop="datePublished"]'),
                            inner_soup.select_one('meta[property="article:published_time"]')
                        ]
                        for meta in meta_tags:
                            if meta and meta.get('content'):
                                iso_str = meta.get('content')
                                try:
                                    date_part = iso_str.split('T')[0].split(' ')[0]
                                    date = datetime.fromisoformat(date_part)
                                    date_text = date.strftime('%B %d, %Y')
                                    break
                                except: pass
            except Exception:
                pass
        
        if title and link:
            out.append({
                'title': title, 
                'link': link, 
                'date': date, 
                'date_text': date_text or '—', 
                'source': 'vnexpress'
            })
            
    seen = set()
    return [it for it in out if not (it['link'] in seen or seen.add(it['link']))]

def parse_atta(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    nodes = soup.select('#resource-section-list .article-list-item.article-type-article')
    out = []
    for n in nodes:
        a = n.select_one('h4.article-title a[href]')
        if not a:
            continue
        title = a.get_text().strip()
        link = absolute_url(a.get('href'), base_url)
        d_el = n.select_one('.article-meta-list-item.mod-published-date')
        date_text = d_el.get_text().strip() if d_el else ''
        date = parse_day_month_year(date_text) or parse_day_month(date_text)
        if title and link:
            out.append({'title': title, 'link': link, 'date': date, 'date_text': date_text, 'source': 'atta'})
    return out

def parse_visadone(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    out = []
    title_links = soup.select('h3.entry-title a')
    for a in title_links:
        title = a.get_text().strip()
        link = absolute_url(a.get('href'), base_url)
        date_text = ''
        date = None
        container = a
        while container:
            time_el = container.select_one('time.entry-date, time')
            if time_el:
                date_text = time_el.get_text().strip()
                iso = time_el.get('datetime')
                if iso:
                    try:
                        date = normalize_date(datetime.fromisoformat(iso.replace('Z', '+00:00')))
                    except Exception:
                        date = parse_month_day_year(date_text) or parse_day_month(date_text)
                else:
                    date = parse_month_day_year(date_text) or parse_day_month(date_text)
                break
            container = container.parent
        if title and link:
            out.append({'title': title, 'link': link, 'date': date, 'date_text': date_text, 'source': 'visadone'})
    seen = set()
    return [it for it in out if not (it['link'] in seen or seen.add(it['link']))]

def parse_bal_sitemap(base_url, max_items=30):
    out = []
    try:
        scraper = cloudscraper.create_scraper(browser={'browser': 'chrome', 'platform': 'windows', 'desktop': True})
        sitemap_url = 'https://www.bal.com/sitemap-posttype-bal_news.xml'
        response = scraper.get(sitemap_url, timeout=15)
        response.raise_for_status()
        sitemap = BeautifulSoup(response.text, 'xml')
        urls = sitemap.find_all('url')[:max_items]

        for url_tag in urls:
            loc = url_tag.find('loc').get_text(strip=True) if url_tag.find('loc') else ''
            if '/immigration-news/' not in loc:
                continue
            lastmod = url_tag.find('lastmod').get_text(strip=True) if url_tag.find('lastmod') else ''
            date = None
            date_text = ''
            if lastmod:
                try:
                    date = normalize_date(datetime.fromisoformat(lastmod))
                    date_text = date.strftime('%B %d, %Y')
                except Exception:
                    date = None
            try:
                post_resp = scraper.get(loc, timeout=15)
                post_resp.raise_for_status()
                # Dummy parse title just to avoid complex logic here
                inner_soup = BeautifulSoup(post_resp.text, 'html.parser')
                title_el = inner_soup.find('h1')
                title = title_el.get_text().strip() if title_el else ''
            except Exception:
                title = ''
            if not title:
                title = loc.rstrip('/').split('/')[-1].replace('-', ' ').replace('_', ' ').title()
            out.append({'title': title, 'link': loc, 'date': date, 'date_text': date_text, 'source': 'bal'})
    except Exception as e:
        print(f"BAL Sitemap 解析出错: {e}")
    return out

def parse_bal(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    out = []
    items = soup.select('div.recommended-box, .recommended-box')
    for it in items:
        title_el = it.select_one('a.recommended-box__link h3.line-under') or it.select_one('h3.line-under')
        title = title_el.get_text().strip() if title_el else ''
        link_el = it.select_one('a.recommended-box__link[href]') or it.select_one('a[href*="/immigration-news/"]')
        if not link_el:
            continue
        link = absolute_url(link_el.get('href'), base_url)
        date_el = it.select_one('span.date')
        date_text = date_el.get_text().strip() if date_el else ''
        date = parse_month_day_year(date_text) if date_text else None
        if title and link:
            out.append({'title': title, 'link': link, 'date': date, 'date_text': date_text, 'source': 'bal'})
    if out: return out
    return parse_bal_sitemap(base_url)

def parse_fragomen(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    out = []
    anchors = soup.select('a.galleryView')
    for a in anchors:
        title_el = a.select_one('span.rte-title-mode')
        if not title_el: continue
        title = title_el.get_text().strip()
        link = absolute_url(a.get('href'), base_url)
        date_text = ''
        date = None
        prev_span = a.find_previous(lambda tag: tag.name == 'span' and '|' in tag.get_text())
        if prev_span:
            raw = prev_span.get_text().strip()
            m = re.search(r'([A-Za-zÀ-ÿ\.]+\s+\d{1,2},\s*\d{4})', raw)
            if m:
                date_text = m.group(1)
                date = parse_month_day_year(date_text)
        out.append({'title': title, 'link': link, 'date': date, 'date_text': date_text, 'source': 'fragomen'})
    seen = set()
    return [it for it in out if not (it['link'] in seen or seen.add(it['link']))]

def parse_travelobiz(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    container = soup.select_one('div.entries') or soup
    items = container.select('article.entry-card')
    out = []
    for it in items:
        a = it.select_one('h2.entry-title a')
        if not a:
            continue
        title = a.get_text().strip()
        link = absolute_url(a.get('href'), base_url)
        t = it.select_one('time.ct-meta-element-date') or it.select_one('time')
        date = None
        if t:
            dt = t.get('datetime')
            if dt:
                try:
                    parsed = datetime.fromisoformat(dt.replace('Z', '+00:00'))
                    date = normalize_date(parsed)
                except:
                    pass
        if not date and t:
            date_text = t.get_text().strip()
            m = re.match(r'(\d{1,2})/(\d{1,2})/(\d{4})', date_text)
            if m:
                date = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            else:
                m = re.match(r'(\d{4})-(\d{1,2})-(\d{1,2})', date_text)
                if m:
                    date = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        out.append({'title': title, 'link': link, 'date': normalize_date(date), 'date_text': t.get('datetime') or t.get_text().strip() if t else '', 'source': 'travelobiz'})
    seen = set()
    return [it for it in out if not (it['link'] in seen or seen.add(it['link']))]

def parse_visamundi(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    arts = soup.select('article')
    out = []
    for a in arts:
        t_a = a.select_one('h2.entry-title a[href]')
        if not t_a: continue
        title = t_a.get_text().strip()
        link = absolute_url(t_a.get('href'), base_url)
        date = None
        date_text = ''
        pick = a.select_one('time[datetime]')
        if pick:
            date_text = pick.get_text().strip()
            iso = pick.get('datetime')
            if iso:
                try:
                    date = normalize_date(datetime.fromisoformat(iso.replace('Z', '+00:00')))
                except: pass
        if not date:
            raw_text = a.get_text()
            date = parse_es_date(raw_text)
            if date: date_text = str(date)
        if title and link:
            out.append({'title': title, 'link': link, 'date': date, 'date_text': date_text, 'source': 'visamundi'})
    return out


def parse_et_travel(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    links = soup.find_all('a', href=True)
    out = []
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.9',
        'Referer': base_url,
    }
    scraper = None  # cloudscraper 实例延迟创建，只在普通 requests 失败时才用
    
    valid_links = []
    for a in links:
        h = a.find(['h2', 'h3'])
        if not h: continue
        title = h.get_text().strip()
        if len(title) < 15: continue
        link = absolute_url(a['href'], base_url)
        if '/news/visas-and-passports/' in link:
            valid_links.append({'title': title, 'link': link})
            
    valid_links = valid_links[:20]
    
    for idx, item in enumerate(valid_links):
        title = item['title']
        link = item['link']
        date = None
        date_text = ''
        
        print(f"  -> 正在抓取 ET Travel 内页 ({idx+1}/{len(valid_links)}): {title[:25]}...")
        
        # 请求间隔一下，避免请求太密集被网站限流/封锁（这很可能是之前只有第1条能抓到日期、
        # 后面全部失败的原因：连续高速请求触发了反爬虫机制）
        if idx > 0:
            time.sleep(1.5)
        
        inner_res = None
        try:
            # 先用普通 requests，比 cloudscraper 快很多，成功率其实通常也够
            r = requests.get(link, headers=headers, timeout=15)
            if r.status_code == 200:
                inner_res = r
            else:
                print(f"     普通请求返回状态码 {r.status_code}，尝试 cloudscraper...")
        except Exception as e:
            print(f"     普通请求失败: {e}，尝试 cloudscraper...")
        
        if inner_res is None:
            try:
                if scraper is None:
                    scraper = cloudscraper.create_scraper(browser={'browser': 'chrome', 'platform': 'windows', 'desktop': True})
                r2 = scraper.get(link, timeout=20)
                if r2.status_code == 200:
                    inner_res = r2
                else:
                    print(f"     cloudscraper 也失败，状态码 {r2.status_code}")
            except Exception as e:
                print(f"     cloudscraper 请求失败: {e}")
        
        if inner_res is not None:
            try:
                inner_soup = BeautifulSoup(inner_res.text, 'html.parser')
                # ET Travel 的页面 class 名会不定期改版（例如 .author-section 已经不存在了），
                # 所以不再依赖具体的 class，而是直接在整页文字里用正则找 "Published On ..." / "Updated On ..."
                raw_text = inner_soup.get_text(separator=' ')
                m_auth = re.search(r'(?:Published|Updated)\s*On\s*([A-Za-z]{3,})\s+(\d{1,2}),\s*(\d{4})', raw_text, re.IGNORECASE)
                if m_auth:
                    date_text = f"{m_auth.group(1).capitalize()} {m_auth.group(2)}, {m_auth.group(3)}"
                    date = parse_month_day_year(date_text)
                
                if not date:
                    meta_tags = [
                        inner_soup.select_one('meta[property="article:published_time"]'),
                        inner_soup.select_one('meta[name="pubdate"]'),
                        inner_soup.select_one('meta[itemprop="datePublished"]')
                    ]
                    for meta in meta_tags:
                        if meta and meta.get('content'):
                            iso_str = meta.get('content')
                            try:
                                date_only = re.split(r'[T\s]', iso_str)[0]
                                date = datetime.fromisoformat(date_only)
                                date_text = date.strftime('%B %d, %Y')
                                break
                            except: pass
                
                if not date:
                    print(f"     页面已获取但未匹配到日期文字（可能页面结构又变了）")
            except Exception as e:
                print(f"     解析内页失败: {e}")
            
        if title and link:
            out.append({'title': title, 'link': link, 'date': date, 'date_text': date_text or '—', 'source': 'et-travel'})
            
    seen = set()
    return [it for it in out if not (it['link'] in seen or seen.add(it['link']))]

def business_standard_date(link):
    """Business Standard 的文章网址末尾自带发布日期：...-1YYMMDDNNNNN_1.html"""
    m = re.search(r'-1(\d{2})(\d{2})(\d{2})\d{5}_1\.html', link or '')
    if not m:
        return None
    return safe_datetime(2000 + int(m.group(1)), int(m.group(2)), int(m.group(3)))

def is_relevant_business_standard(title, link):
    """只保留签证/移民类文章（移民专栏，或标题明确提到签证）。
    旧版抓的是搜索页，混进了两千多条股市、政治等无关新闻。"""
    if '/immigration/' in (link or ''):
        return True
    title = title or ''
    if re.search(r'mastercard|credit card', title, re.IGNORECASE):  # Visa 信用卡，不是签证
        return False
    return bool(re.search(r'\b(visas?|h-?1b|green cards?|passports?|work permits?)\b', title, re.IGNORECASE))

def clean_business_standard(posts):
    """清理历史数据：删除无关文章，并给缺日期的文章从网址补上日期。"""
    out = []
    for p in posts:
        if p.get('source') == 'business-standard':
            if not is_relevant_business_standard(p.get('title'), p.get('link')):
                continue
            if not p.get('date'):
                d = business_standard_date(p.get('link'))
                if d:
                    p = {**p, 'date': d.isoformat(), 'date_text': d.strftime('%d %b %Y')}
        out.append(p)
    return out

def parse_business_standard(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    out = []
    # 不依赖 class 名（网站改版会变），直接找标题里的文章链接
    for a in soup.select('h2 a[href], h3 a[href], h4 a[href]'):
        title = a.get_text().strip()
        link = absolute_url(a.get('href'), base_url).split('?')[0]
        date = business_standard_date(link)
        if not title or not date or not is_relevant_business_standard(title, link):
            continue
        out.append({'title': title, 'link': link, 'date': date, 'date_text': date.strftime('%d %b %Y'), 'source': 'business-standard'})
    seen = set()
    return [it for it in out if not (it['link'] in seen or seen.add(it['link']))]

def parse_egypt_independent(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    out = []
    for container in soup.select('.container-wrapper.post-element'):
        title_a = container.select_one('h2.thumb-title a[href]') or container.select_one('.thumb-title a[href]')
        if not title_a:
            continue
        title = title_a.get_text().strip()
        if not title:
            continue
        link = absolute_url(title_a.get('href'), base_url)
        date = None
        date_text = ''
        date_el = container.select_one('.post-meta .date') or container.select_one('span.date')
        if date_el:
            date_text = date_el.get_text().strip()
            date = parse_month_day_year(date_text)
        out.append({'title': title, 'link': link, 'date': date, 'date_text': date_text or '—', 'source': 'egypt-independent'})
    seen = set()
    return [it for it in out if not (it['link'] in seen or seen.add(it['link']))]

def parse_travelandtourworld(html, base_url):
    soup = BeautifulSoup(html, 'html.parser')
    out = []
    items = soup.select('.NewsList li') or soup.select('li')
    for li in items:
        title_a = li.select_one('.cat-h1 h1 a[href]') or li.select_one('.cat-h1 a[href]')
        if not title_a:
            continue
        title = title_a.get_text().strip()
        if not title:
            continue
        link = absolute_url(title_a.get('href'), base_url)
        date = None
        date_text = ''
        date_el = li.select_one('p.text-date')
        if date_el:
            raw = date_el.get_text(separator=' ').strip()
            # 日期文字前面带星期几（比如 "Thursday, July 16, 2026"），先把 "Month Day, Year" 这部分单独提取出来
            m = re.search(r'([A-Za-z]+\s+\d{1,2},\s*\d{4})', raw)
            if m:
                date_text = m.group(1)
                date = parse_month_day_year(date_text)
        out.append({'title': title, 'link': link, 'date': date, 'date_text': date_text or '—', 'source': 'travelandtourworld'})
    seen = set()
    return [it for it in out if not (it['link'] in seen or seen.add(it['link']))]

def parse_items_from_html(html, base_url):
    from urllib.parse import urlparse
    host = urlparse(base_url).netloc
    if 'e.vnexpress.net' in host: return parse_vne(html, base_url)
    if 'visasnews.com' in host: return parse_vn(html, base_url)
    if 'buch-dein-visum.de' in host: return parse_bdv(html, base_url)
    if 'atta.travel' in host: return parse_atta(html, base_url)
    if 'visamundi.co' in host: return parse_visamundi(html, base_url)
    if 'visadone.com' in host: return parse_visadone(html, base_url)
    if 'bal.com' in host: return parse_bal(html, base_url)
    if 'fragomen.com' in host: return parse_fragomen(html, base_url)
    if 'travelobiz.com' in host: return parse_travelobiz(html, base_url)
    if 'economictimes.indiatimes.com' in host: return parse_et_travel(html, base_url)
    if 'business-standard.com' in host: return parse_business_standard(html, base_url)
    if 'egyptindependent.com' in host: return parse_egypt_independent(html, base_url)
    if 'travelandtourworld.com' in host: return parse_travelandtourworld(html, base_url)
    return []

def scrape_website(url):
    print(f"  -> 正在爬取: {url}")
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
    
    try:
        # 第一层尝试：普通请求
        res = requests.get(url, headers=headers, timeout=15)
        res.raise_for_status()
        html = res.text
        return parse_items_from_html(html, url)
    except:
        # 第二层尝试：Cloudscraper 绕过防火墙
        try:
            scraper = cloudscraper.create_scraper(browser={'browser': 'chrome', 'platform': 'windows', 'desktop': True})
            res = scraper.get(url, timeout=25)
            html = res.text
            return parse_items_from_html(html, url)
        except Exception as e:
            print(f"抓取失败 {url}: {e}")
            return []

def main():
    print(f"Iniciando extracción de noticias...")
    all_posts = []

    for url in websites:
        posts = scrape_website(url)
        # 报告每个来源的结果；0 条时在 GitHub Actions 页面显示黄色警告，避免悄悄漏抓
        dates = [p['date'] for p in posts if isinstance(p.get('date'), datetime)]
        if posts:
            newest = max(normalize_date(d) for d in dates).strftime('%Y-%m-%d') if dates else 'sin fecha'
            print(f"     {len(posts)} artículos, {len(posts) - len(dates)} sin fecha, más reciente: {newest}")
        else:
            print(f"::warning title=Fuente sin resultados::0 artículos de {url} (posible bloqueo o cambio de diseño)")
        for post in posts:
            date = post.get('date')
            date = normalize_date(date) if isinstance(date, datetime) else date
            post['date'] = date
            # 不再按天数预先过滤：所有成功抓取到的文章都直接收录进历史存档，
            # "只看最近几天"这件事交给 visa_news.html 页面里的日期筛选框（daysFilter）在浏览器端处理。
            # 这样可以避免"文章第一次被抓到时恰好超过窗口期，就永远进不了历史库"的问题。
            all_posts.append(post)

    all_posts.sort(key=lambda x: x.get('date') or datetime.min, reverse=True)

    html_content = '''<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <title>Análisis de Noticias de Visados</title>
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <style>
    body { font-family: 'Segoe UI', Arial, sans-serif; margin: 20px; background-color: #f9f9f9; }
    h1 { color: #333; }
    table { width: 100%; border-collapse: collapse; background: white; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
    th, td { border: 1px solid #ddd; padding: 12px; text-align: left; }
    th { background-color: #004a99; color: white; }
    tr:nth-child(even) { background-color: #f2f2f2; }
    a { color: #007bff; text-decoration: none; font-weight: bold; }
    a:hover { text-decoration: underline; }
    .filters { margin-bottom: 20px; padding: 15px; background: #fff; border-radius: 8px; border: 1px solid #ddd; }
    .filters input, .filters button { margin: 5px; padding: 8px; border: 1px solid #ccc; border-radius: 4px; }
    .filters button { background-color: #28a745; color: white; border: none; cursor: pointer; }
    .filters button:hover { background-color: #218838; }
  </style>
</head>
<body>
  <h1>Noticias Recientes de Visados</h1>
  <div class="filters">
    <input type="text" id="keyword" placeholder="Buscar palabra clave...">
    <label>Desde:</label> <input type="date" id="startDate">
    <label>Hasta:</label> <input type="date" id="endDate">
    <input type="number" id="daysFilter" placeholder="Últimos X días" min="0">
    <button onclick="filterTable()">Filtrar Resultados</button>
  </div>
  <div class="filters">
    <label>Traducir a:</label>
    <select id="translateLang">
      <option value="es">Español</option>
      <option value="zh-CN">中文</option>
      <option value="ko">한국어</option>
      <option value="ja">日本語</option>
    </select>
    <button onclick="translatePage()">Traducir</button>
    <button onclick="restoreOriginal()">Mostrar Original</button>
    <span id="translateStatus" style="margin-left:10px; color:#666; font-size:13px;"></span>
  </div>
  <table id="newsTable">
    <thead>
      <tr>
        <th>Título</th>
        <th>Fuente</th>
        <th>Fecha</th>
        <th>Enlace</th>
      </tr>
    </thead>
    <tbody>'''

    for post in all_posts:
        title = post.get('title', '')
        source = post.get('source', '')
        date = post.get('date')
        row_date = date.strftime('%Y-%m-%d') if date else '—'
        display_date = date.strftime('%d-%m-%Y') if date else 'Desconocida'
        link = post.get('link', '')
        title_esc = html_module.escape(title)
        source_esc = html_module.escape(source)
        html_content += f'''
      <tr data-date="{row_date}" data-title="{title_esc.lower()}">
        <td class="t-title" data-original="{title_esc}"><strong>{title}</strong></td>
        <td class="t-source" data-original="{source_esc}">{source}</td>
        <td>{display_date}</td>
        <td><a href="{link}" target="_blank">Ver Noticia</a></td>
      </tr>'''

    html_content += '''
    </tbody>
  </table>
  <script>
    function filterTable() {
      const keyword = document.getElementById('keyword').value.toLowerCase();
      const startDate = document.getElementById('startDate').value;
      const endDate = document.getElementById('endDate').value;
      const daysFilter = parseInt(document.getElementById('daysFilter').value) || 0;
      const rows = document.querySelectorAll('#newsTable tbody tr');
      
      let filterStartDate = startDate;
      let filterEndDate = endDate;
      
      if (daysFilter > 0) {
        const today = new Date();
        const cutoff = new Date(today);
        cutoff.setDate(today.getDate() - (daysFilter - 1));
        filterStartDate = cutoff.toISOString().split('T')[0];
        filterEndDate = today.toISOString().split('T')[0];
      }
      
      rows.forEach(row => {
        const title = row.getAttribute('data-title');
        const date = row.getAttribute('data-date');
        let show = true;
        
        if (keyword && !title.includes(keyword)) show = false;
        if (filterStartDate && date !== '—' && date < filterStartDate) show = false;
        if (filterEndDate && date !== '—' && date > filterEndDate) show = false;
        
        row.style.display = show ? '' : 'none';
      });
    }

    // ------------------ 翻译功能 ------------------
    // 用的是 Google 翻译网页版内部使用的免费接口（不需要 API Key，
    // 但不是官方正式支持的方式，量太大或太频繁可能会被临时限流）。
    const translateCache = {};

    async function translateText(text, lang) {
      const cacheKey = lang + '|' + text;
      if (translateCache[cacheKey]) return translateCache[cacheKey];
      if (!text || !text.trim()) return text;
      const url = 'https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=' + encodeURIComponent(lang) + '&dt=t&q=' + encodeURIComponent(text);
      const res = await fetch(url);
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const data = await res.json();
      const translated = data[0].map(seg => seg[0]).join('');
      translateCache[cacheKey] = translated;
      return translated;
    }

    async function translatePage() {
      const lang = document.getElementById('translateLang').value;
      const statusEl = document.getElementById('translateStatus');
      const cells = Array.from(document.querySelectorAll('.t-title, .t-source'));
      let done = 0, failed = 0;
      statusEl.textContent = 'Traduciendo 0/' + cells.length + '...';

      // 分批处理，避免一次性发太多请求触发限流
      const batchSize = 5;
      for (let i = 0; i < cells.length; i += batchSize) {
        const batch = cells.slice(i, i + batchSize);
        await Promise.all(batch.map(async cell => {
          const original = cell.getAttribute('data-original');
          try {
            const translated = await translateText(original, lang);
            if (cell.classList.contains('t-title')) {
              cell.innerHTML = '<strong>' + translated + '</strong>';
            } else {
              cell.textContent = translated;
            }
          } catch (e) {
            failed++;
          }
          done++;
          statusEl.textContent = 'Traduciendo ' + done + '/' + cells.length + '...' + (failed ? (' (' + failed + ' fallidos)') : '');
        }));
      }
      statusEl.textContent = failed
        ? ('Traducción completa, ' + failed + ' elemento(s) fallaron.')
        : 'Traducción completa.';
    }

    function restoreOriginal() {
      document.querySelectorAll('.t-title').forEach(cell => {
        cell.innerHTML = '<strong>' + cell.getAttribute('data-original') + '</strong>';
      });
      document.querySelectorAll('.t-source').forEach(cell => {
        cell.textContent = cell.getAttribute('data-original');
      });
      document.getElementById('translateStatus').textContent = '';
    }
  </script>
</body>
</html>'''

    with open('visa_news.html', 'w', encoding='utf-8') as f:
        f.write(html_content)

    serializable_posts = []
    for post in all_posts:
        if post.get('link') and has_duplicate_path_segment(post['link']):
            continue
        item = post.copy()
        if isinstance(item.get('date'), datetime):
            item['date'] = item['date'].isoformat()
        serializable_posts.append(item)

# ------------------ 合并旧数据并去重 ------------------
    existing_posts = []
    if os.path.exists('visa_data.json'):
        try:
            with open('visa_data.json', 'r', encoding='utf-8') as f:
                raw_existing = json.load(f)
            # 清理历史遗留的"路径重复"坏链接（老版本 absolute_url 拼接 bug 造成的僵尸数据）
            before_count = len(raw_existing)
            existing_posts = [p for p in raw_existing if not (p.get('link') and has_duplicate_path_segment(p['link']))]
            removed_count = before_count - len(existing_posts)
            if removed_count > 0:
                print(f"🧹 清理了 {removed_count} 条历史遗留的坏链接记录（路径重复）")
            before_count = len(existing_posts)
            existing_posts = clean_business_standard(existing_posts)
            if before_count > len(existing_posts):
                print(f"🧹 清理了 {before_count - len(existing_posts)} 条与签证无关的 Business Standard 文章")
        except Exception as e:
            print(f"读取旧数据失败 (Ignorando archivo anterior): {e}")

    # 使用字典来去重，以新闻的 link 作为唯一标识符 (Key)
    merged_dict = {}
    
    # 先把旧数据放进字典
    for post in existing_posts:
        if 'link' in post:
            merged_dict[post['link']] = post
            
    # 再把新抓取的数据放进字典 (如果有重复链接，新数据会覆盖旧数据)
    for post in serializable_posts:
        if 'link' in post:
            merged_dict[post['link']] = post

    # 将合并后的字典转回列表
    final_posts = list(merged_dict.values())

    # 按照日期重新降序排序 (最新的在最前)
    final_posts.sort(key=lambda x: x.get('date') or "", reverse=True)

    # ------------------ 保存最终数据 ------------------
    with open('visa_data.json', 'w', encoding='utf-8') as f:
        json.dump(final_posts, f, ensure_ascii=False, indent=4)

    print(f"✅ Extracción completada.")
    print(f"   - Noticias nuevas/actualizadas hoy: {len(serializable_posts)}")
    print(f"   - Total histórico guardado en JSON: {len(final_posts)}")
    print("Los archivos 'visa_news.html' y 'visa_data.json' han sido generados con éxito.")

if __name__ == "__main__":
    main()
