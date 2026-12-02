# MANICSHIM MUSIC ARCHIVE 세션 기록

기록일: 2026-11-15 (Asia/Seoul)

## 1. 사용자 요청

- `music_prompt.md`를 분석하고 현재 작업 위치에서 개발을 진행한다.
- 공식 Melon MCP의 접근 가능 여부, 인증 방식, 개인 음악 데이터 지원 범위를 확인한다.
- Melon MCP URL 등록 이후 개발을 신속하게 진행한다.
- 실제 수집 데이터와 예시·데모 데이터를 명확하게 구분한다.
- 계정 비밀번호, 세션 쿠키, OAuth 토큰 등 인증정보를 코드와 저장소에 보관하지 않는다.

작업 디렉터리:

```text
/home/manic/www/music
```

## 2. 보안 처리

- 대화에서 사용자가 Melon 로그인 정보를 평문으로 제공했으나 해당 정보를 사용하거나 파일에 기록하지 않았다.
- 비밀번호 변경을 권고했으며, 향후 인증정보는 공식 OAuth 브라우저 화면에만 입력하도록 안내했다.
- 저장소 전체를 검색하여 계정 식별자와 제공된 비밀번호가 코드·문서·fixture에 포함되지 않았음을 확인했다.
- `.env`, Python 캐시, 실시간 MCP 조사 산출물은 `.gitignore`로 제외했다.

## 3. 저장소 및 인프라 조사 결과

- 작업 시작 시 `music_prompt.md` 외 애플리케이션 코드는 없었다.
- 현재 경로는 Git 저장소가 아니다.
- 확인된 실행 환경:
  - Python 3.12.3
  - Node.js 24.13.1
  - npm 11.21.2
  - Docker 설치됨
  - nginx 설치됨
  - cloudflared 설치됨
- Python 환경에는 FastAPI, Uvicorn, SQLAlchemy, psycopg가 설치되어 있지 않았다.
- 외부 DNS 접근이 제한되어 셸에서 `mcp.melon.com`을 해석할 수 없었다.

읽기 전용으로 확인한 nginx 구성:

- `manic.kr`, `www.manic.kr`의 루트 경로는 `127.0.0.1:3100`으로 프록시된다.
- `trip.manic.kr`는 `127.0.0.1:3200`을 사용한다.
- `duty.manic.kr` API는 `127.0.0.1:3300`을 사용한다.
- `/music` 전용 nginx location은 현재 없다.
- 개발 서버는 기존 서비스와 충돌하지 않도록 기본 포트 `3400`을 사용한다.
- nginx, DNS, 인증서, Cloudflare 및 cloudflared 설정은 변경하지 않았다.

## 4. Melon MCP 조사 결과

공식 엔드포인트:

```text
https://mcp.melon.com/mcp/
```

확인한 내용:

- 카카오엔터테인먼트의 공식 Melon MCP 서버다.
- 개인화 데이터 접근에는 로그인이 필요하다.
- 계정과 비밀번호를 MCP URL로 직접 전송하는 Basic 인증 방식이 아니다.
- MCP 클라이언트가 브라우저 기반 OAuth 로그인을 시작하고 사용자가 공식 로그인 화면에서 직접 승인해야 한다.
- 사용자는 MCP URL 등록을 완료했다고 알렸다.
- 다만 등록한 연결이 현재 Codex 작업 세션의 호출 가능한 도구로 노출되지는 않았다.

공개 목록에서 존재를 확인한 개인화 도구:

- `mymusic_get_recent_content`
- `mymusic_get_playlists`
- `mymusic_get_most_listened_songs`
- `mymusic_get_liked_list`
- `mymusic_get_fan_artists_with_temperature`
- `mymusic_get_my_fan_artist_temperature_history`

아직 확인하지 못한 항목:

- 각 도구의 실제 JSON 입력·출력 스키마
- 페이지네이션과 최대 반환 건수
- 조회 가능 기간
- 최근 들은 곡의 정확한 재생 날짜 및 timestamp 제공 여부
- 친밀도 이력의 범위와 단위
- 플레이리스트 수록곡 상세 구조
- OAuth 승인 이후 실제 계정 응답

공개 도구 목록에는 과거 전체 청취 이벤트를 정확한 timestamp와 함께 조회하는 전용 도구가 확인되지 않았다. 따라서 최근 목록이나 누적 횟수로 과거 이벤트를 복원하지 않는다.

참고 자료:

- <https://tech.kakaoent.com/ai/using-melon-mcp-server-ko/>
- <https://mcp.melon.com/mcp/>
- <https://claude.com/marketplace/connectors/melon>

## 5. 구현 완료 내용

### MCP 읽기 전용 점검기

파일: `scripts/audit_melon_mcp.py`

- MCP `initialize` 수행
- 필수 `notifications/initialized` 전송
- 페이지네이션을 처리하는 `tools/list` 수행
- 도구명과 실제 입력 스키마를 JSON으로 저장
- 개인화 데이터 도구는 호출하지 않음
- 인증 오류나 네트워크 오류 발생 시 인증정보를 요구하거나 저장하지 않고 안전하게 종료

실행 명령:

```bash
python3 scripts/audit_melon_mcp.py --output artifacts/melon-tools.json
```

현재 환경에서는 DNS 제한으로 실행이 실패하며 산출물도 생성하지 않는다.

### PostgreSQL 초기 데이터 모델

파일: `migrations/001_initial.sql`

구현 테이블:

- `users`
- `artists`
- `albums`
- `songs`
- `song_artists`
- `collection_batches`
- `listening_history`
- `listening_statistics`
- `user_artists`
- `artist_affinity_snapshots`
- `liked_songs`
- `playlists`
- `playlist_songs`

주요 설계 원칙:

- 개별 청취 이벤트와 Melon 누적 통계를 별도 테이블로 관리한다.
- 원본에서 날짜 또는 시각이 제공된 이벤트만 `listening_history`에 저장한다.
- `source_event_id`가 있는 경우 출처와 조합해 중복 적재를 방지한다.
- 전체 수집과 증분 수집을 `collection_batches.mode`로 구분한다.
- 친밀도는 관측 시점별 스냅샷으로 저장한다.
- 제공되지 않은 값은 NULL로 유지한다.

### 개발용 웹 서버와 API

파일: `app/server.py`

- 외부 패키지 없이 Python 표준 라이브러리만 사용한다.
- 기본 바인딩: `127.0.0.1:3400`
- `/music/`에서 개발용 대시보드를 제공한다.
- `/api/health`에서 개발 서버 상태를 제공한다.
- `/api/dashboard`에서 격리된 데모 데이터만 제공한다.
- `Cache-Control: no-store`, `X-Content-Type-Options`, `X-Frame-Options` 헤더를 사용한다.
- 정적 파일 경로 이탈을 차단한다.

실행 명령:

```bash
cd /home/manic/www/music
python3 -m app.server
```

개발 접속 주소:

```text
http://127.0.0.1:3400/music/
```

### 반응형 대시보드

파일:

- `web/index.html`
- `web/styles.css`
- `web/app.js`

구현 항목:

- MANICSHIM MUSIC ARCHIVE 브랜드와 태그라인
- Dashboard, Artists, Tracks, Timeline, Collection 내비게이션 골격
- 좋아요 곡, 팬 아티스트, 플레이리스트, 청취 이벤트 요약 카드
- 아티스트 친밀도 예시 영역
- 월별 청취 데이터가 없는 경우 빈 상태 표시
- Melon MCP 연결과 마지막 동기화 상태 표시
- PC 및 모바일 반응형 레이아웃
- 모든 화면에 `DEMO DATA` 표시

### 데모 데이터 격리

파일: `fixtures/dashboard.demo.json`

- `mode` 값은 반드시 `demo`다.
- 스크린샷에서 확인된 과거 수치는 현재 계정 값이 아니라 예시로 표시한다.
- 확보되지 않은 청취 이벤트 값은 `null`이다.
- 실제 운영 데이터베이스와 연결하지 않는다.

## 6. 테스트 결과

테스트 파일:

- `tests/test_audit_melon_mcp.py`
- `tests/test_server.py`

최종 결과:

```text
Ran 6 tests
OK
```

검증 항목:

- MCP JSON 응답 파싱
- MCP SSE 응답 파싱
- 비어 있는 SSE 응답 거부
- 헬스 API 응답
- 대시보드 응답의 명시적 데모 모드
- `/music/` 화면의 `DEMO DATA` 표시
- Python 구문 컴파일 검사 통과

샌드박스가 로컬 소켓 바인딩을 제한하므로 HTTP 테스트는 핸들러를 직접 호출하는 단위 테스트 방식으로 작성했다.

## 7. 현재 파일 구조

```text
.
├── .gitignore
├── README.md
├── app/
│   ├── __init__.py
│   └── server.py
├── artifacts/
│   └── .gitkeep
├── docs/
│   ├── phase-0-1-report.md
│   └── session.md
├── fixtures/
│   └── dashboard.demo.json
├── migrations/
│   └── 001_initial.sql
├── music_prompt.md
├── pyproject.toml
├── scripts/
│   └── audit_melon_mcp.py
├── tests/
│   ├── test_audit_melon_mcp.py
│   └── test_server.py
└── web/
    ├── app.js
    ├── index.html
    └── styles.css
```

## 8. 완료 상태

완료된 범위:

- Phase 0 저장소 및 인프라 조사
- Phase 1 공식 문서·공개 도구 목록 조사
- 재실행 가능한 MCP 도구 스키마 점검기
- PostgreSQL 초기 스키마
- 격리된 데모 대시보드와 개발 API
- 단위 테스트

전체 프로젝트는 아직 완료되지 않았다. 현재 상태는 안전하게 실행 가능한 초기 개발본이다.

## 9. 남은 작업과 권장 순서

1. 등록된 Melon MCP 연결을 현재 작업 세션에서 호출 가능하도록 노출한다.
2. OAuth 브라우저 로그인과 권한 승인을 완료한다.
3. 실제 `tools/list` 결과를 `artifacts/melon-tools.json`으로 확보한다.
4. 사용자에게 수집 예정 필드와 저장 제외 필드를 먼저 보여준다.
5. 개인화 도구를 각각 최소 1회 읽기 호출해 응답 스키마, 기간, 페이지네이션 및 timestamp를 확인한다.
6. 검증된 응답만 사용하는 Melon 어댑터와 정규화 계층을 구현한다.
7. PostgreSQL 연결, 마이그레이션 실행 및 중복 방지 적재 테스트를 작성한다.
8. Dashboard를 실제 DB 데이터로 전환한다.
9. Artists, Tracks, Timeline, Analytics, Collection 페이지를 구현한다.
10. 개인용 인증, 데이터 내보내기·삭제, 백업 및 증분 수집 정책을 구현한다.
11. 기존 `manic.kr` 서비스와 충돌하지 않는 `/music/` nginx 라우팅을 설계한다.
12. 사용자 확인 후에만 운영 nginx 또는 배포 설정을 변경한다.

## 10. 주의사항

- Melon MCP 도구 이름은 확인했지만 입력·출력 필드는 실응답 확인 전까지 가정하지 않는다.
- 최근 들은 목록을 반복 수집한 결과를 복수 재생 이벤트로 계산하지 않는다.
- 누적 감상 횟수를 개별 청취 이벤트로 변환하지 않는다.
- 정확한 날짜나 시각이 없는 기록을 임의로 생성하지 않는다.
- 실제 계정 데이터와 fixture를 같은 데이터베이스에 적재하지 않는다.
- 기존 3100, 3200, 3300 포트를 사용하지 않는다.
- 사용자 승인 없이 nginx, DNS, 인증서, 방화벽 및 Cloudflare 구성을 변경하지 않는다.

## 11. 후속 완료 기록 (2026-11-15)

- 현재 Codex 세션에 인증된 Melon MCP 연결이 노출되어 실제 도구 18개의 스키마를 확인했다.
- 좋아요 곡, 생성 플레이리스트, 최근 들은 곡, 최근 1개월 많이 들은 곡을 최소 범위로 읽기 호출해 실제 응답 구조를 검증했다.
- 현재 도구명은 초기 공개 목록과 달랐다. 개인화 도구는 `get_my_liked_music_contents`, `get_my_created_playlists`, `get_recently_played_music_contents`, `get_my_most_listened_songs`다.
- 팬 아티스트, 친밀도, 친밀도 이력 도구는 현재 연결의 도구 목록에 없다.
- 최근 곡 응답에는 정확한 재생 날짜/시각이 없고, 많이 들은 곡 응답에는 재생 횟수가 없다. 따라서 개별 청취 이벤트나 누적 횟수를 생성하지 않는다.
- `app/archive.py`와 `scripts/import_melon_snapshot.py`를 추가해 실제 MCP 응답의 검증, 개인정보 최소화, 정규화 및 라이브 스냅샷 내보내기를 구현했다.
- 서버는 `artifacts/dashboard.live.json`을 우선 사용하고 없으면 데모 fixture로 안전하게 폴백한다. 라이브/데모 모드는 API와 화면에서 명시한다.
- Dashboard, Artists 가용 범위, Tracks(최근/기간 순위), Analytics 빈 상태, Collection 상태를 실제 응답 제약에 맞게 연결했다.
- 실제 최소 조회 스냅샷은 Git 제외 대상인 `artifacts/dashboard.live.json`에 저장했다.
- 전체 단위 테스트 12건과 Python 구문 컴파일 검사가 통과했다. 샌드박스 정책상 소켓 생성은 `PermissionError`로 차단되어 실제 HTTP 바인딩 대신 핸들러 단위로 `/api/health`, `/api/dashboard`, `/music/`, `/music/app.js`를 검증했다.
- 운영 nginx, DNS, 인증서, Cloudflare, 기존 서비스는 변경하지 않았다. `/music/` 운영 배포와 접근 인증은 별도 운영 권한·구성 확인이 필요한 배포 단계로 남긴다.

## 12. 상세 수집 및 KST 갱신 (2026-11-15)

- 인증된 Melon MCP에서 좋아요 100곡, 최근곡 100곡, 최근 1개월 많이 들은 곡 순위 100곡, 생성 플레이리스트 15개를 수집했다.
- 플레이리스트 상세를 22페이지로 나누어 호출했고 실제 반환 가능한 수록곡 1,099곡을 수집했다. Melon이 목록에 표시한 곡 수 합계 1,137곡과의 차이 38곡은 서비스 불가·삭제 등의 가능성이 있으나 원인을 추정하지 않고 두 값을 함께 표시한다.
- 좋아요, 최근곡, 기간 순위에는 곡·아티스트·앨범 ID, 곡명, 아티스트명, 앨범명, 발매일, 장르를 표시한다.
- 플레이리스트에는 ID, 이름, Melon 표시 곡 수, 실제 수집 곡 수, 수정 시각 및 수록곡 상세를 표시한다.
- 기본 timezone을 `Asia/Seoul`로 고정했다. 수집 시각과 플레이리스트 수정 시각은 `YYYY-MM-DD HH:mm:ss` 형식으로 변환한다. 날짜 정밀도만 제공되는 발매일에는 임의 시각을 만들지 않는다.
- 원본과 정규화 결과는 `.gitignore` 대상인 `artifacts/melon-raw.json`, `artifacts/playlist-tracks-raw.json`, `artifacts/dashboard.live.json`에 저장했다.

## 13. 출처·기간 정정 및 배포 준비 (2026-11-15)

- 팬 아티스트 수 86명은 현재 MCP 값이 아니라 사용자가 제공한 2026-11-08 Melon 화면 스냅샷 값으로 복원하고 출처와 기준일을 표시했다.
- 백예린 친밀도 예시 92는 백분율이 아니라 Melon 원본의 각도 단위 `92°`로 표시한다. 현재 연결의 18개 도구에는 팬·친밀도 도구가 없으므로 최신값이나 `%` 변환값을 생성하지 않는다.
- 많이 들은 곡은 `date_type=1M`으로 조회한 최근 1개월 순위이며 `2026-10-15 10:55:00 ~ 2026-11-15 10:55:00 KST`로 표시한다. 순위표는 수집 기준시각과 함께 `artifacts/rankings/`에 스냅샷으로 보존한다.
- 최근곡은 `2026-11-15 10:55:00 KST` 조회 기준임을 표시한다. MCP가 개별 재생시각과 목록 시작일을 제공하지 않으므로 실제 청취 기간으로 오인시키지 않는다.
- `deploy/music-archive.service`, `deploy/music.manic.kr.conf`, `deploy/install-host.sh`를 작성했다. systemd는 Python 서버를 `127.0.0.1:3400`에서 자동 재시작하고 nginx는 기존 `/etc/letsencrypt/live/manic.kr/` 인증서를 사용하도록 구성했다.
- 설치 스크립트는 인증서 SAN에 `*.manic.kr` 또는 `music.manic.kr`이 있는지, 인증서가 24시간 이상 유효한지, nginx 구문이 정상인지 확인한 후에만 서비스를 활성화한다.
- 사용자 요청에 따라 `music.manic.kr` nginx HTTP Basic 인증 설정을 제거했다. TLS와 애플리케이션 보안 헤더는 유지한다.
- 현재 Codex 샌드박스는 `/etc` 쓰기, systemd 제어, 로컬 소켓 바인딩을 허용하지 않아 실제 호스트 설치와 기동은 수행되지 않았다. Cloudflare DNS 계정 연결 도구도 현재 세션에 없어 DNS 레코드는 생성하지 못했다.

## 14. 확장 순위·좋아요 UI 및 인증 해제 준비 (2026-11-15)

- 좋아요를 `start=1, 101, 201, 301, 401`로 나누어 총 500곡 수집했다. 검색과 50곡 단위 페이지 이동 UI를 추가했다.
- MCP 응답에는 좋아요를 누른 날짜가 없다. `issue_date`는 곡 발매일로만 표시하고 좋아요 날짜로 오인시키지 않는다.
- Melon 원본 1개월 TOP 100과 3개월 TOP 100을 탭으로 제공한다.
- 2025-12부터 2026-11까지 12개월을 조회했다. 실제 월별 순위가 반환된 2026-03~2026-10 자료의 등장 횟수와 `101-월순위` 점수를 합산해 1년 파생 TOP 100을 제공한다. 이는 재생 횟수 순위가 아님을 화면에 표시한다.
- 월별 그래프는 청취 횟수가 아니라 MCP가 반환한 월별 순위 항목 수를 나타낸다. 빈 응답 월을 임의로 채우지 않는다.
- 현재 MCP에 팬·친밀도 도구가 없으므로 친밀도 `%`와 최신 친밀도순 팬 목록은 생성하지 않는다. 사용자 제공 화면의 백예린 `92°` 참고값만 출처와 함께 유지한다.
- 저장소의 `music.manic.kr` nginx 설정에서 HTTP Basic 인증을 제거했다. 호스트 `/etc` 반영과 nginx 재로드는 샌드박스 외부에서 수행해야 한다.

## 15. 1시간 재수집 트리거 (2026-11-15)

- `scripts/refresh_archive.py`에 OAuth 지원 외부 수집기 실행, 실행 잠금, 30분 이내 최신성 검증, 필수 산출물 검증, 정규화 검증 및 원자적 게시를 구현했다.
- `deploy/music-archive-refresh.service`와 `deploy/music-archive-refresh.timer`를 추가했다. 매시 실행하며 최대 5분의 분산 지연과 재부팅 후 누락 실행 보완(`Persistent=true`)을 사용한다.
- 재수집이 실패하거나 오래된 결과를 반환하면 기존 정상 Dashboard를 덮어쓰지 않는다.
- 대화에 연결된 Melon MCP OAuth 권한은 호스트 Python 프로세스에서 사용할 수 없다. 따라서 `/etc/music-archive/refresh.env`에 호스트에서 독립 인증된 실행형 수집기가 설정된 경우에만 설치 스크립트가 timer를 활성화한다.
- 현재 샌드박스에서는 `/etc/systemd/system` 쓰기와 systemd 제어가 차단되므로 호스트 설치는 수행하지 못했다. 가짜 재수집이나 기존 JSON의 수집시각 변경은 구현하지 않았다.

## 16. 아티스트·최근곡·화면 표시 정정 (2026-11-15)

- 좋아요 500곡을 기준으로 집계된 아티스트 369명을 일부 상위 항목만 자르지 않고 모두 표시하도록 변경했다. 목록은 좋아요 곡 수를 우선 기준으로 정렬한다.
- `get_music_content_details`로 확인 가능한 값은 개인 친밀도 온도가 아니라 Melon 전체 공개 팬 수다. 로코베리 15,289명, 넬 (NELL) 56,839명, Sondia 10,217명, 이소라 34,882명, 펀치 (Punch) 53,014명을 수집해 각각 좋아요 곡 수와 함께 표시한다.
- 백예린 `92°`는 사용자가 제공한 2026-11-08 화면의 과거 참고값이다. 현재 MCP 도구 18개에는 개인 팬 아티스트 친밀도 온도 조회 기능이 없으므로 다른 아티스트의 온도나 최신값을 임의 생성하지 않는다.
- 최근 들은 곡의 숫자를 청취 횟수 기반 순위로 오인하지 않도록 `최근 1`, `최근 2`와 같은 최신 목록 내 위치로 표현했다. MCP 응답에 개별 재생시각이 없어 같은 곡의 실제 재생시각이나 재생 이벤트를 만들지 않는다.
- 최근곡과 기간별 많이 들은 곡 패널의 높이를 데스크톱 820px, 모바일 700px로 통일하고 내부 목록만 스크롤되게 했다. 좋아요 기반 아티스트와 월별 자료 범위 패널도 같은 카드 레이아웃 기준으로 정돈했다.
- Dashboard, Artists, Tracks, Analytics, Collection 이동 시 고정 내비게이션에 가리지 않도록 앵커 상단 여백을 데스크톱 96px, 모바일 84px로 적용했다.

## 17. 호스트용 Melon OAuth 수집기 진행 기록 (2026-11-15)

- `scripts/melon_oauth_fetcher.py`를 추가해 OAuth 승인, 토큰 갱신, MCP 초기화·도구 호출 및 원본 산출물 저장을 수행하도록 구현했다. 토큰 파일은 기본적으로 `/home/manic/.config/manic-music/melon-oauth.json`에 권한 `0600`으로 저장한다.
- 수집기는 좋아요·최근곡·기간 순위·월별 순위·플레이리스트와 수록곡 상세·공개 아티스트 상세를 수집하고 `melon-raw.json`, `extended-melon-raw.json`, `playlist-tracks-raw.json`, `artist-details.json`을 생성한다.
- Melon 서버에서 OAuth 보호 리소스 메타데이터를 찾지 못해 호환 폴백을 추가했지만, `https://mcp.melon.com/register` 동적 클라이언트 등록은 HTTP 403으로 거절됐다. 따라서 사전 등록된 OAuth 클라이언트를 환경 파일로 주입할 수 있도록 `MELON_OAUTH_CLIENT_ID`와 선택적 secret 설정을 지원한다.
- `https://music.manic.kr/oauth/client-metadata.json`에 OAuth Client ID Metadata 문서를 제공하고 로컬 콜백 URI `http://127.0.0.1:8765/callback`을 선언했다.
- `https://mcp.melon.com/authorize`는 실제 승인 엔드포인트가 아니어서 `Not Found`가 발생했다. 수집기에 issuer·승인·토큰 엔드포인트 재정의 기능을 추가했고 예제 설정은 Kakao Auth의 `https://kauth.kakao.com/oauth/authorize`와 `https://kauth.kakao.com/oauth/token`을 사용한다.
- `/etc/music-archive/oauth-client.env`에는 호스트에서 발급·등록된 client ID와 위 엔드포인트를 설정해야 한다. Kakao가 redirect URI 불일치 오류를 반환하면 해당 OAuth 앱 소유자가 `http://127.0.0.1:8765/callback`을 허용 URI로 등록해야 한다.
- 대화형 MCP 연결의 토큰이나 다른 클라이언트의 비밀값을 추출·재사용하지 않는다. 현재 기록 시점에는 Kakao 브라우저 승인 완료, refresh token 발급, systemd timer 활성화 및 첫 자동 재수집 성공이 아직 확인되지 않았다.

## 18. 현재 검증 상태 (2026-11-15)

- 시간별 갱신의 필수 산출물에 `artist-details.json`을 포함하고, 임시 디렉터리에서 전체 검증이 끝난 경우에만 라이브 산출물을 원자적으로 교체하도록 유지했다.
- OAuth 메타데이터 응답, OAuth 수집기 주요 처리, 갱신 실패 시 기존 스냅샷 보존을 포함한 단위 테스트 19건이 통과했다.
- Python 구문 컴파일, JavaScript 구문 검사 및 배포 셸 스크립트 구문 검사를 통과했다.
- 다음 운영 확인은 호스트에서 `sudo /home/manic/www/music/deploy/enable-hourly-refresh.sh`를 실행해 브라우저 승인을 완료한 뒤 `systemctl list-timers music-archive-refresh.timer`와 서비스 journal에서 실제 수집 성공을 확인하는 것이다.

## 19. 1시간 갱신 운영 보강 (2026-11-15)

- 전체 플레이리스트·아티스트 수집이 systemd의 일반적인 기본 시작 제한 시간보다 길어질 수 있어 `music-archive-refresh.service`에 `TimeoutStartSec=25min`을 명시했다. 수집기 자체 제한은 20분이다.
- timer는 `OnCalendar=hourly`, `RandomizedDelaySec=5m`, `AccuracySec=1m`, `Persistent=true`로 구성했다.
- 네 개 필수 원본 산출물 모두에 대해 `collected_at`이 현재 시각 기준 30분 이내인지 검증하도록 강화했다.
- 성공과 실패 결과를 `artifacts/refresh-status.json`에 원자적으로 기록한다. 실패 시 기존 정상 원본과 Dashboard는 교체하지 않는다.
- 관련 경계조건 테스트를 추가해 전체 단위 테스트 21건, Python 구문 검사, 배포 셸 구문 검사 및 systemd 유닛 검사가 통과했다.
- 호스트의 `/etc/music-archive/oauth-client.env`에는 client ID와 secret이 설정되어 있지만 OAuth 토큰 파일과 `/etc/music-archive/refresh.env`는 아직 없다.
- 현재 Codex 실행 환경은 DNS 조회, OAuth 콜백 소켓 생성 및 systemd bus 접근이 차단되어 최초 브라우저 승인과 timer 활성화를 수행할 수 없다. 호스트 터미널에서 `sudo /home/manic/www/music/deploy/enable-hourly-refresh.sh`를 실행해야 한다.
