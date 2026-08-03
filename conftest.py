"""pytest 공통 설정 — .env 선로드 (Python 3.14 argless load_dotenv 보완).

각 테스트의 `_db_available()`은 인자 없는 `load_dotenv()`로 DATABASE_URL을 읽는데,
Python 3.14에서 python-dotenv `find_dotenv()`의 프레임 워크가 깨져 .env를 못 올린다.
그 결과 DB 통합테스트가 **DB가 떠 있어도 거짓 skip**된다.

여기서 **repo 루트 .env를 명시 경로로** 한 번 로드하면 DATABASE_URL이 `os.environ`에
올라가고, 각 테스트의 argless `load_dotenv()`는 no-op이 되어 DB 테스트가 정상 실행된다.
`override=False`(기본)라 셸에 이미 설정된 값은 덮어쓰지 않고, .env가 없으면 조용히 무시한다.
Python 3.11/CI에선 argless load_dotenv가 정상이라 이 파일은 중복이지만 무해하다.
"""
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")
