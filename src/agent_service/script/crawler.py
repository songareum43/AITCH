"""
rag_source_crawler.py
반도체 Etch RAG 지식베이스 (Error Manual DB / Process Knowledge DB) 구축용
공개 자료 자동 수집 스크립트.

수집 대상 (전부 공개 접근 가능한 자료만 포함):
  - 대학 나노팹/클린룸 RIE·ICP 장비 SOP PDF  -> Error Manual DB
  - MIT OpenCourseWare 반도체 공정/Etch 강의자료 -> Process Knowledge DB
  - arXiv 논문 (plasma etch, FDC, virtual metrology 등) -> Process Knowledge DB
  - Wikipedia 개요 문서 -> Process Knowledge DB

주의 (중요):
  1. 이 스크립트는 "공개 접근 가능한" 자료만 대상으로 합니다.
     March Plasma 매뉴얼처럼 재배포 금지 문구가 있는 자료, SEMI 표준 원문(유료)처럼
     로그인/구매가 필요한 자료는 포함하지 않았습니다.
  2. 각 사이트의 robots.txt를 확인하고, 요청 사이 딜레이(REQUEST_DELAY_SEC)를 두어
     서버에 부담을 주지 않도록 설계했습니다. 대량으로 돌리기 전에 각 사이트 이용약관을
     한 번 더 확인하세요.
  3. 다운로드한 원문은 그대로 RAG에 넣지 말고, 청킹·요약·재작성 단계를 거쳐야 합니다
     (특히 논문/Wikipedia는 인용 출처를 metadata에 남겨두는 걸 권장합니다).

사용법:
  pip install requests beautifulsoup4 pypdf feedparser --break-system-packages
  python rag_source_crawler.py

출력 구조:
  ./rag_sources/
    error_manual_db/
      university_sop/         (다운로드한 SOP PDF 원본)
      university_sop_text/     (PDF에서 추출한 텍스트, 청킹 전 단계)
    process_knowledge_db/
      mit_ocw/
      arxiv_papers/
      wikipedia/
    manifest.csv               (수집한 모든 문서의 출처/파일 매핑 - metadata source 필드용)
"""

import csv
import os
import time
import re
import urllib.robotparser
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

# ----------------------------------------------------------------------------
# 설정
# ----------------------------------------------------------------------------

OUTPUT_ROOT = "rag_sources"
REQUEST_DELAY_SEC = 2.0  # 요청 사이 대기 시간 (서버 부하 방지)
USER_AGENT = "RAG-KB-Research-Bot/1.0 (educational project; contact: your-email@example.com)"
TIMEOUT = 20

HEADERS = {"User-Agent": USER_AGENT}

# 1) 대학 나노팹 SOP 직접 다운로드 목록 (Error Manual DB 소스)
#    필요할 때마다 이 리스트에 URL만 추가하면 됩니다.
UNIVERSITY_SOP_PDFS = [
    "https://nanofab.sites.olt.ubc.ca/files/2025/06/OxfordCOBRA_ICP_SOP_01.pdf",
    "http://web.mit.edu/scholvin/www/mq753/Documents/SOP.SAMCO.pdf",
    "https://opticscenter.charlotte.edu/wp-content/uploads/sites/505/2023/06/NanoFabrication_Facility_Safety_and_Standard_Operating_Procedures.pdf",
]

# 2) MIT OCW 코스 페이지 (Process Knowledge DB 소스) - 페이지를 크롤링해서 PDF 링크를 찾음
MIT_OCW_COURSE_PAGES = [
    "https://ocw.mit.edu/courses/6-780-semiconductor-manufacturing-spring-2003/pages/lecture-notes/",
    "https://ocw.mit.edu/courses/6-774-physics-of-microfabrication-front-end-processing-fall-2004/pages/lecture-notes/",
    "https://ocw.mit.edu/courses/6-777j-design-and-fabrication-of-microelectromechanical-devices-spring-2007/pages/lecture-notes/",
]

# 3) arXiv 검색 쿼리 (Process Knowledge DB 소스)
ARXIV_QUERIES = [
    "plasma etch fault detection classification semiconductor",
    "virtual metrology semiconductor manufacturing",
    "tool to tool matching semiconductor equipment",
]
ARXIV_MAX_RESULTS_PER_QUERY = 5

# 4) Wikipedia 문서 제목 (Process Knowledge DB 소스, 개요/용어 정리용)
WIKIPEDIA_TITLES = [
    "Reactive-ion_etching",
    "Plasma_etching",
    "SECS/GEM",
    "Statistical_process_control",
    "Western_Electric_rules",
]

# ----------------------------------------------------------------------------
# 공통 유틸
# ----------------------------------------------------------------------------

_robots_cache = {}


def is_allowed_by_robots(url: str) -> bool:
    """robots.txt 확인. 파싱 실패 시 보수적으로 True(허용)를 반환하되 경고 출력."""
    parsed = urlparse(url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    if base not in _robots_cache:
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(urljoin(base, "/robots.txt"))
        try:
            rp.read()
        except Exception:
            print(f"  [경고] robots.txt를 읽지 못함: {base} (계속 진행)")
            _robots_cache[base] = None
        else:
            _robots_cache[base] = rp
    rp = _robots_cache[base]
    if rp is None:
        return True
    return rp.can_fetch(USER_AGENT, url)


def safe_get(url: str, **kwargs):
    if not is_allowed_by_robots(url):
        print(f"  [건너뜀] robots.txt에서 금지: {url}")
        return None
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT, **kwargs)
        resp.raise_for_status()
        return resp
    except requests.RequestException as e:
        print(f"  [실패] {url} -> {e}")
        return None
    finally:
        time.sleep(REQUEST_DELAY_SEC)


def ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)


def safe_filename(name: str) -> str:
    name = re.sub(r"[^\w\-.]+", "_", name)
    return name[:150]


def extract_pdf_text(pdf_path: str, txt_path: str):
    if PdfReader is None:
        print("  [알림] pypdf 미설치 - 텍스트 추출 생략")
        return
    try:
        reader = PdfReader(pdf_path)
        text_parts = []
        for i, page in enumerate(reader.pages):
            text_parts.append(f"\n--- page {i + 1} ---\n")
            text_parts.append(page.extract_text() or "")
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write("".join(text_parts))
    except Exception as e:
        print(f"  [실패] PDF 텍스트 추출 실패 ({pdf_path}) -> {e}")


# manifest: 모든 다운로드 파일의 출처 기록 (RAG metadata의 source 필드로 그대로 사용)
manifest_rows = []


def record_manifest(doc_type, title, source_url, local_path):
    manifest_rows.append(
        {
            "doc_type": doc_type,
            "title": title,
            "source_url": source_url,
            "local_path": local_path,
        }
    )


# ----------------------------------------------------------------------------
# 1) 대학 나노팹 SOP 다운로드 -> Error Manual DB
# ----------------------------------------------------------------------------

def download_university_sops():
    print("\n[1/4] 대학 나노팹 SOP 다운로드 (Error Manual DB) ...")
    out_pdf_dir = os.path.join(OUTPUT_ROOT, "error_manual_db", "university_sop")
    out_txt_dir = os.path.join(OUTPUT_ROOT, "error_manual_db", "university_sop_text")
    ensure_dir(out_pdf_dir)
    ensure_dir(out_txt_dir)

    for url in UNIVERSITY_SOP_PDFS:
        fname = safe_filename(os.path.basename(urlparse(url).path) or "sop.pdf")
        pdf_path = os.path.join(out_pdf_dir, fname)
        print(f"  받는 중: {url}")
        resp = safe_get(url)
        if resp is None:
            continue
        with open(pdf_path, "wb") as f:
            f.write(resp.content)
        txt_path = os.path.join(out_txt_dir, fname.replace(".pdf", ".txt"))
        extract_pdf_text(pdf_path, txt_path)
        record_manifest("error_manual", fname, url, pdf_path)
        print(f"  저장: {pdf_path}")


# ----------------------------------------------------------------------------
# 2) MIT OCW 강의자료 -> Process Knowledge DB
# ----------------------------------------------------------------------------

def crawl_mit_ocw():
    print("\n[2/4] MIT OCW 강의자료 수집 (Process Knowledge DB) ...")
    out_dir = os.path.join(OUTPUT_ROOT, "process_knowledge_db", "mit_ocw")
    ensure_dir(out_dir)

    for course_url in MIT_OCW_COURSE_PAGES:
        print(f"  코스 페이지 확인: {course_url}")
        resp = safe_get(course_url)
        if resp is None:
            continue
        soup = BeautifulSoup(resp.text, "html.parser")
        pdf_links = set()
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if href.lower().endswith(".pdf"):
                pdf_links.add(urljoin(course_url, href))

        if not pdf_links:
            print("    PDF 링크를 찾지 못함 (페이지 구조가 다를 수 있음 - 수동 확인 필요)")
            continue

        for pdf_url in pdf_links:
            fname = safe_filename(os.path.basename(urlparse(pdf_url).path))
            pdf_path = os.path.join(out_dir, fname)
            print(f"    받는 중: {pdf_url}")
            r = safe_get(pdf_url)
            if r is None:
                continue
            with open(pdf_path, "wb") as f:
                f.write(r.content)
            record_manifest("process_knowledge", fname, pdf_url, pdf_path)


# ----------------------------------------------------------------------------
# 3) arXiv 논문 -> Process Knowledge DB
# ----------------------------------------------------------------------------

def search_arxiv():
    print("\n[3/4] arXiv 논문 검색/다운로드 (Process Knowledge DB) ...")
    out_dir = os.path.join(OUTPUT_ROOT, "process_knowledge_db", "arxiv_papers")
    ensure_dir(out_dir)

    for query in ARXIV_QUERIES:
        print(f"  검색어: {query}")
        api_url = (
            "http://export.arxiv.org/api/query?"
            f"search_query=all:{requests.utils.quote(query)}"
            f"&start=0&max_results={ARXIV_MAX_RESULTS_PER_QUERY}"
        )
        resp = safe_get(api_url)
        if resp is None:
            continue
        soup = BeautifulSoup(resp.text, "xml")
        for entry in soup.find_all("entry"):
            title = entry.title.text.strip().replace("\n", " ")
            pdf_url = None
            for link in entry.find_all("link"):
                if link.get("title") == "pdf":
                    pdf_url = link.get("href")
                    break
            if not pdf_url:
                continue
            fname = safe_filename(title)[:80] + ".pdf"
            pdf_path = os.path.join(out_dir, fname)
            print(f"    받는 중: {title[:60]}...")
            r = safe_get(pdf_url)
            if r is None:
                continue
            with open(pdf_path, "wb") as f:
                f.write(r.content)
            record_manifest("process_knowledge", title, pdf_url, pdf_path)


# ----------------------------------------------------------------------------
# 4) Wikipedia 개요 문서 -> Process Knowledge DB
# ----------------------------------------------------------------------------

def fetch_wikipedia():
    print("\n[4/4] Wikipedia 개요 문서 수집 (Process Knowledge DB) ...")
    out_dir = os.path.join(OUTPUT_ROOT, "process_knowledge_db", "wikipedia")
    ensure_dir(out_dir)

    for title in WIKIPEDIA_TITLES:
        api_url = (
            "https://en.wikipedia.org/w/api.php?"
            f"action=query&prop=extracts&explaintext=1&format=json&titles={title}"
        )
        print(f"  받는 중: {title}")
        resp = safe_get(api_url)
        if resp is None:
            continue
        data = resp.json()
        pages = data.get("query", {}).get("pages", {})
        for page_id, page in pages.items():
            extract = page.get("extract", "")
            if not extract:
                continue
            fname = safe_filename(title) + ".txt"
            txt_path = os.path.join(out_dir, fname)
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write(extract)
            source_url = f"https://en.wikipedia.org/wiki/{title}"
            record_manifest("process_knowledge", title, source_url, txt_path)


# ----------------------------------------------------------------------------
# manifest 저장
# ----------------------------------------------------------------------------

def save_manifest():
    manifest_path = os.path.join(OUTPUT_ROOT, "manifest.csv")
    with open(manifest_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["doc_type", "title", "source_url", "local_path"]
        )
        writer.writeheader()
        writer.writerows(manifest_rows)
    print(f"\n완료. manifest 저장: {manifest_path} (총 {len(manifest_rows)}건)")


def main():
    ensure_dir(OUTPUT_ROOT)
    download_university_sops()
    crawl_mit_ocw()
    search_arxiv()
    fetch_wikipedia()
    save_manifest()


if __name__ == "__main__":
    main()