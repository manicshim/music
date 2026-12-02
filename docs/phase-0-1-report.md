# Phase 0/1 조사 보고서

조사 기준일: 2026-11-15 (Asia/Seoul)

공식 출처:

- 카카오엔터테인먼트 기술 블로그: <https://tech.kakaoent.com/ai/using-melon-mcp-server-ko/>
- Melon MCP endpoint: <https://mcp.melon.com/mcp/>
- 게시자·로그인·도구 목록 교차 확인: <https://claude.com/marketplace/connectors/melon>

## 환경 및 충돌 가능성

- 작업 디렉터리에는 지시서 외 기존 애플리케이션이 없고 Git 저장소도 아니다.
- 설치 확인: Python 3.12.3, Node.js 24.13.1, Docker, nginx, cloudflared.
- `manic.kr`/`www.manic.kr`의 nginx 루트 경로는 `127.0.0.1:3100`으로 프록시된다.
  따라서 새 앱을 같은 포트에 띄우면 기존 서비스와 충돌한다.
- `/music` location은 현재 nginx 설정에 없다. 향후 적용하려면 기존 3100 앱의
  라우트로 통합하거나 별도 포트와 명시적 `/music/` 프록시를 설계해야 한다.
- `duty.manic.kr`는 3300 API와 정적 파일, `trip.manic.kr`는 3200을 사용한다.
- 운영 nginx, DNS, 인증서, cloudflared 설정은 변경하지 않았다.

## Melon MCP 확인표

| 항목 | 확인 결과 | 근거/제약 |
|---|---|---|
| 공식 MCP 접속 | 공개 엔드포인트 확인 / 로컬 실접속 불가 | 카카오엔터테인먼트 공식 문서가 `https://mcp.melon.com/mcp/`를 안내한다. 현재 샌드박스는 외부 DNS를 차단한다. |
| 인증 방식 | OAuth 로그인 필요 | 공식 게시자 커넥터가 Sign-in required로 표시한다. 브라우저 승인 전 개인 데이터 호출 금지. |
| 최근 들은 곡 | 도구 존재 확인 | `mymusic_get_recent_content`; 입력/출력 스키마는 실접속 후 검증 필요. |
| 많이 들은 곡 | 도구 존재 확인 | `mymusic_get_most_listened_songs`; 기간·페이지네이션 미확인. |
| 팬 아티스트 | 도구 존재 확인 | `mymusic_get_fan_artists_with_temperature`; 반환 필드 미확인. |
| 친밀도 | 도구 존재 확인 | 팬 아티스트 도구명상 temperature 제공. 실제 단위·필드 미확인. |
| 친밀도 이력 | 도구 존재 확인 | `mymusic_get_my_fan_artist_temperature_history`; 조회 기간 미확인. |
| 좋아요 | 도구 존재 확인 | `mymusic_get_liked_list`; 좋아요 시각 제공 여부 미확인. |
| 플레이리스트 | 도구 존재 확인 | `mymusic_get_playlists`; 수록곡은 별도 상세 도구 가능, 개인 목록 응답 미검증. |
| 과거 전체 청취 이벤트 | 미지원으로 취급 | 공개 도구 목록에는 전체 이벤트/정확한 timestamp 조회 도구가 없다. 최근/집계 도구만으로 복원하지 않는다. |

공개 도구 목록은 26개이며 위 개인화 6종 외에 검색, 차트, 상세, 추천,
재생 및 스트리밍 리포트 도구가 포함된다. 이름의 존재만 확인했으며 실제
JSON Schema와 응답 데이터는 인증된 실호출 전까지 확정하지 않는다.

## 구현 게이트

1. 네트워크가 가능한 환경에서 `scripts/audit_melon_mcp.py`를 실행해 실제
   `tools/list` JSON Schema를 저장하고 검토한다.
2. 공식 MCP 호스트의 브라우저 OAuth로 사용자가 직접 승인한다.
3. 호출 전 수집 예정 필드와 저장하지 않을 민감 필드를 사용자에게 제시한다.
4. 최소 범위의 읽기 호출로 날짜/시각, 페이지네이션, 최대 기간 및 누적치의
   의미를 확인한다.
5. 그 결과를 기준으로 DB 마이그레이션과 수집기를 작성한다.

현재 확인되지 않은 스키마를 가정해 수집기와 데이터베이스를 만들지 않은 것은
지시서의 “확인되지 않은 도구·필드를 하드코딩하지 않는다”는 완료 조건에 따른다.
