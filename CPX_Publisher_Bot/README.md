# Study Desk · CPX 게시자 봇

Study Desk는 영국 학생용 목표 평균 계산기에 기존 회원 전용 설문 메뉴를 붙인 작은 웹앱이다. 회원은 CPX에서 본인의 경험으로 설문에 참여한다. 봇은 설문 연결, 회원별 적립·취소, 게시자 수수료 계산을 처리한다. 은행 입금 대조와 실제 PayPal 지급은 운영자가 관리한다.

## Mac에서 데모 열기

압축을 풀고 **Start_Mac.command**를 열면 기본 브라우저가 열린다. Python 3.9 이상이 필요하다. 추가 패키지나 계정 없이 데모 전체를 실행할 수 있다. 터미널에서는 압축을 푼 폴더에서 아래 명령을 실행한다.

~~~sh
python3 publisher.py
~~~

**데모 열기 → 예시 적립 → 같은 통지 재전송 → 입금 대조 → 출금 신청 → 가상 출금 지급** 순서로 누른다. 예시 총액 $10에 회원 보상 $7이 한 번 잡힌다. 입금 대조 전에는 출금할 수 없다. 지급 후 **최근 적립 취소**를 누르면 회원 잔액에 조정이 걸린다. 다시 **입금 대조**를 누르면 게시자 입금에도 취소가 반영된다. 모든 숫자는 모의 거래다. 브라우저 세션은 최대 30일간 유지된다.

## 월 10만 원을 내려면

아래는 게시자가 받을 수 있는 **비용 전 마진**과 목표 거래 수를 이해하기 위한 가정이다. CPX가 보장하는 단가·배분율·환율이 아니다. 1포인트를 US $0.01로 정한 앱에서, 취소 반영 후 유효 적립 한 건당 게시자 총액 $1, 월 고정비 $5, USD 1당 1,400원을 가정했다. 별도 송금·환전·홍보 비용과 세금은 이 예시에서 0으로 놓았다.

| 회원 보상 | 유효 건당 운영자 몫 | 월 10만 원에 필요한 유효 건수 |
|---|---:|---:|
| 60포인트 ($0.60) | $0.40 | 192건 |
| 70포인트 ($0.70) | $0.30 | 255건 |
| 80포인트 ($0.80) | $0.20 | 383건 |

계산은 (원화 목표 ÷ 가정 환율 + 월 고정비) ÷ (건당 총액 − 회원 보상 − 건당 비용)을 올림한다. 영(0) 이하 마진은 목표에 도달할 수 없다. 사용자가 없으면 설문 수수료는 $0이다.

~~~sh
python3 publisher.py plan --gross-usd 1 --points 70 --monthly-cost-usd 5 --krw-per-usd 1400 --target-krw 100000
~~~

초기 검증은 이미 계산기나 원서비스를 쓰는 회원 중 동의한 사람에게만 제공하는 방식이다. 회원별 실제 응답을 CPX가 확인한다. 광고비를 지출하기 전 유입 경로별 설문을 연 회원 수, 취소 반영 적립 건수와 마진을 report에서 본다. 첫 입금 명세가 나오면 가정 단가를 실제 수치로 교체한다. 70포인트 예시에서 매달 5건씩 완료하는 활성 회원이 51명이어야 255건이다. 신규 방문자 수, 스크린아웃률, 재방문율은 별도로 검증해야 한다.

## 게시자 계정과 웹서비스 연결

학교가 답변한 특정 연구 참가와 사이트에서 수수료를 받는 사업은 서로 다른 활동이다. 영국 Student 조건 ST 26.5는 예외에 해당하는 경우 외에 자영업·사업 활동을 제한한다. 실제 운영에는 해당 형태에 적용되는 체류 조건과 CPX의 앱 승인이 필요하다. CPX 약관 §5.2에는 수수료 창출을 위해 현금·포인트·경품으로 방문자를 끌어들이는 것을 제한하는 조항이 있다. 이 모델의 기존 회원용 보상·PayPal 지급 조건을 그대로 기재해 CPX에 검토받는다. 서명된 앱 약정이 다른 경우 그 약정에 맞춰 운영 조건을 바꾼다.

1. 게시자 등록 시 개발 중인 앱도 설명할 수 있다. 자신의 서비스 주소, 주 이용자, 실제 유입 경로와 이용 규모를 적는다. 독립적인 계산기는 공개 화면에 있고 설문은 기존 회원 메뉴에서만 열린다.
2. 승인된 앱의 통화 설정을 확인한다. 이 코드에서는 **1사이트 포인트 = US $0.01**이다. 예시 배분은 게시자 $1당 70포인트다. CPX가 화면에 표시하고 콜백으로 보낸 사이트 포인트를 그대로 회원에게 반영한다. 다시 70%를 곱하지 않는다. 포인트 단위나 총액 정의가 다른 앱은 매핑을 맞춘 뒤 사용한다.
3. 서비스 주소와 운영자 연락처를 설정한다. 데이터 안내 화면에 CPX의 정보수집, 동의 철회와 삭제 요청 경로가 표시된다. 실제 운영 주체, 보관 기준, 지급 조건과 지역별 요구사항에 맞춰 공개 안내를 검토한다.
4. 공개 서버에는 운영용 WSGI 서버와 HTTPS 프록시를 사용한다. 예를 들어 Gunicorn이 설치된 환경에서 아래와 같이 시작한다. 프록시는 원래 Host를 유지하며 백엔드는 루프백에만 바인드한다. 프록시와 호스팅에서 콜백 경로 및 쿼리, 폼·쿠키를 접근 로그·분석 도구에 기록하지 않도록 한다. 서비스 재시작과 워커들이 같은 **영구 로컬 디스크**를 사용해야 한다. SQLite 파일을 여러 서버가 네트워크 파일시스템으로 공유하는 구성은 지원하지 않는다.

~~~sh
gunicorn --workers 2 --bind 127.0.0.1:8080 wsgi:application
~~~

게시자 신청의 프로젝트 설명란에는 아래 초안을 사용할 수 있다. 심사 시점의 실제 도메인과 이용 규모를 입력한다.

> Study Desk is a pre-launch weighted-average calculator for Korean-speaking university students in the UK. The calculator is freely accessible. Existing members can separately opt in to a CPX survey wall. We propose crediting the user reward displayed by CPX, with 100 site points equivalent to US $1 and manual PayPal redemptions from $5 after settlement. Our public site promotes the study tool. Please confirm whether this existing-member reward and redemption model is eligible for our application, and provide the credit, reversal and original-transaction fields for testing.

| 서버 환경 변수 | 값 |
|---|---|
| PUBLISHER_MODE | live. 기본값은 외부 서비스 호출이 없는 demo |
| PUBLISHER_ORIGIN | 운영 HTTPS 주소. 경로와 마지막 슬래시는 생략 |
| PUBLISHER_DATA | 영구 저장 폴더의 절대 경로 |
| PUBLISHER_CONTACT | 회원의 지급·개인정보 문의를 받을 운영 이메일 |
| CPX_APP_ID / CPX_APP_SECRET | 승인된 앱 ID와 앱의 Secure Hash 키 |
| CPX_CALLBACK_TOKEN | 대시보드와 서버만 공유하는 독립적인 랜덤 64자리 소문자 hex. python3 -c "import secrets; print(secrets.token_hex(32))"로 생성 |
| CPX_CREDIT_STATUS / CPX_REVERSAL_STATUS | 해당 계정 대시보드에서 확인한 적립·취소 코드. 라이브에는 기본값이 없다 |
| CPX_ACK | 성공 본문. 기본값 1. 계정 명세가 요구하면 OK 또는 ok 사용 |
| CPX_TX_HASH | 기본 off. 대시보드가 거래 ID, 하이픈, 앱 비밀키 순서의 MD5 공식을 명시한 경우에만 md5-tx-dash-secret 사용 |
| PUBLISHER_SSO_ORIGIN / PUBLISHER_SSO_KEY | 기존 웹서비스에서 자동 로그인시킬 때만 사용한다. 신뢰하는 원서비스의 HTTPS 주소와 별도의 랜덤 64자리 hex 키를 두 서버에 설정한다 |

서버용 비밀값은 호스팅의 비밀 설정에 넣는다. 사용자 화면, 코드 저장소, 채팅으로 전달하지 않는다. API 키를 넣는 것만으로 공개 도메인, 게시자 계약 또는 트래픽이 생기지 않는다.

### 콜백 매핑과 테스트

공식 공개 문서에서 확인할 수 있는 것은 설문 벽 주소, 회원별 고유 ID, 벽 서명 방식과 게시자 대시보드의 Postback 설정 위치다. 아래는 **이 봇의 수신 규격**이다. 중괄호 매크로, 성공 응답, 취소 원거래 ID와 금액의 의미는 본인 계정에서 검증해야 한다.

~~~sh
python3 publisher.py callback-template
~~~

출력에서 꺾쇠 자리만 서버의 비밀 콜백 키로 바꿔 CPX 대시보드에 등록한다. 전송 방식은 HTTPS GET이다. 주소에 포함한 임의 비밀값을 서버에서 상수시간 비교한다. 거래 해시 옵션을 켜더라도 비밀 주소 인증을 함께 사용한다.

| 봇이 받는 인자 | 매핑할 대시보드 값 |
|---|---|
| state, tx, uid | 적립·취소 상태, 해당 이벤트 거래 ID, 원래 전송한 외부 회원 ID |
| gross, points | 적립 필수. 게시자 측 USD 총액, CPX가 회원에게 표시한 앱 포인트 |
| original | 취소 ID가 적립 ID와 다를 때 **원래 적립 ID**를 담는 값. 원래 ID를 다시 보내는 계정은 생략 |
| txhash | 추가 거래 서명 검증을 사용하기로 한 경우 해당 공식 서명 값 |

승인된 계정의 테스트 기능을 별도 스테이징 앱·데이터 폴더에 연결한다. 적립 하나, 같은 통지 재전송, 취소 하나를 보내고 CPX 표시 보상, 포인트·달러 단위, 본문 응답, 원거래 연결을 비교한다. 계정 설정이 이 규격과 맞지 않으면 필드 매핑을 수정한다. 운영자의 임의 호출이나 테스트 통지는 현금 입금으로 잡지 않는다. 실제 대시보드 자격 증명을 사용한 검증은 이 패키지 제작 시 수행되지 않았다.

### 회원 발급

기존 서비스에 로그인이 있다면 운영자의 개인별 발급 작업도 자동화할 수 있다. 원서비스 서버에서 로그인 상태를 확인한 뒤 아래 함수로 2분간 유효한 1회용 표를 발급한다. existing_id는 서버가 인증한 회원의 고정 ID를 사용하고 channel은 서버가 정한다. 브라우저가 보낸 임의 회원 ID를 대입하면 안 된다. 서로 다른 서비스가 같은 DB에 연결되는 경우 서비스별 접두사를 원래 ID에 붙인다.

~~~python
import os
from member_login import make_ticket

ticket = make_ticket(os.environ["PUBLISHER_SSO_KEY"], existing_id, "study-desk")
~~~

원서비스 페이지의 HTML 폼에서 해당 값만 숨은 **ticket** 필드로 넣어 게시자 앱의 **/sso/enter**에 POST한다. 키는 원서비스 서버에만 둔다. 브라우저가 원서비스의 Origin을 전송할 수 있게 설정한다. 봇은 서명과 출처를 확인하고 기존 회원의 지갑으로 로그인시킨다. 첫 방문에는 같은 원서비스 ID로 지갑 하나를 생성한다. 동일 표 재사용은 거절하며, 다시 발급한 새 표는 원래 지갑으로 연결된다. 회원이 직접 데이터 공유에 동의해야 CPX가 열린다.

원서비스의 기존 회원마다 지속적으로 같은 불투명 ID를 사용한다. 아래 명령을 재시도해도 같은 회원 ID가 돌아온다. 개인 접속 코드는 최초 한 번 표시되며 회원이 자신의 기기에서 로그인할 때 사용한다. 본인 확인 후 recover를 실행하면 기존 코드와 로그인 세션이 해제되고 같은 회원 지갑에 대한 새 코드가 생성된다.

~~~sh
python3 publisher.py member --existing-id member-0042 --channel study-desk
python3 publisher.py recover --existing-id member-0042
~~~

설문 벽을 열 때마다 동의 문안 버전과 시각이 기록된다. CPX에는 임의 회원 ID와 유입 경로 코드가 전달된다. 본래 회원 ID와 PayPal 이메일은 설문 벽에 넣지 않는다. 참가자가 동의를 철회하면 다음 설문 연결에도 새 동의가 필요하다. 이미 열려 있는 외부 설문은 본인이 닫을 수 있다.

## 돈이 실제로 들어왔을 때

약관상 CPX 기본 결제 조건은 청구서 작성 후 NET90이며 광고주의 사후 무효 처리가 가능하다. 보통 $25 미만은 이월되고 연말·계약 종료 예외가 명시돼 있다. 봇은 날짜가 지났다는 이유로 지급 가능액을 자동 증가시키지 않는다.

CPX 거래 명세를 대조해 아래 세 열의 CSV로 준비한다. 이는 봇의 **입력 형식**이다. CPX 원본 다운로드를 그대로 읽는다는 뜻은 아니다. 한 입금에 속하는 모든 거래 행을 넣으며 취소 행에는 원래 적립 ID와 음수 USD 금액을 사용한다.

~~~csv
kind,tx_id,usd
credit,TX-101,1.00
credit,TX-102,2.00
~~~

~~~sh
python3 publisher.py receipt --ref BANK001 --date 2026-12-04 --bank-usd 2.95 --fee-usd 0.05 --csv statement.csv
python3 publisher.py report --month 2026-12
~~~

예시는 실제로 해당 거래가 있어야 실행된다. 은행 입금과 수수료가 USD 표시인 송금 또는 결제 명세로 대조한다. 다른 통화로 수령하면 결제 기관에서 보여주는 USD 정산 금액과 환전 비용을 확인한다. 원거래가 없는 행·중복·금액 불일치 시 파일 전체를 보류한다. 늦은 차감은 다음 정산 명세의 음수 행으로 반영한다. 참조 번호와 내용이 같은 파일은 다시 넣어도 장부가 늘지 않는다.

원거래를 특정할 수 없는 취소는 해당 회원 출금을 보류한다. CPX 명세로 원거래를 확인한 경우에만 연결한다.

~~~sh
python3 publisher.py link-reversal --event REV003 --original TX-101 --evidence CPX-statement-003
~~~

약관 §3.5에 따르면 CPX가 고객지원 차원에서 회원에게 포인트를 주더라도 게시자가 같은 금액을 받지 못할 수 있다. 게시자 총액 0, 회원 보상 양수인 통지도 장부에 보관한다. 지원 내역을 확인하고 운영자가 지급 계정에 자기 자금을 실제로 넣은 경우에만 아래 명령으로 대조한다. 이 금액은 CPX 매출이나 입금에 더하지 않는다. 월별 보고서는 운영자가 조달한 고객지원 보상을 비용으로 반영한다.

~~~sh
python3 publisher.py fund-goodwill --tx SUPPORT-101 --ref OWNER-001 --date 2026-12-04 --usd 0.50
~~~

회원은 입금 대조된 보상이 $5 이상이면 출금을 신청한다. 아래 순서는 **운영자 수동 이체**를 전제로 한다. prepare는 한 운영자만 처리권을 갖도록 출금을 잠근다. 그다음 실제 PayPal 계정에서 수령 주소·금액을 확인하고 신청 ID를 외부 메모로 사용해 송금한다. 재시작이나 응답 유실 시 같은 메모의 외부 이체가 있는지 먼저 대조한다. 송금을 확인한 다음 그 거래 번호로 paid를 기록한다. 이 도구는 PayPal 송금 API를 호출하지 않는다.

~~~sh
python3 publisher.py payout-list
python3 publisher.py payout prepare REQUEST_ID
python3 publisher.py payout-detail REQUEST_ID
python3 publisher.py payout paid REQUEST_ID --reference PAYPAL_ID --date 2026-12-04
~~~

준비 전 신청을 취소하려면 payout cancel을 쓴다. 준비 이후 외부 기관이 미송금을 확인한 경우에만 payout not-sent REQUEST_ID --reference FAILURE_RECORD로 잠금을 해제한다. 지급 후 뒤늦게 취소가 들어오면 외부 송금을 되돌리지 않고 조정액과 부족 잔액을 남긴다. 회원 보상 원금이 선지급되지 않더라도 이런 사후 차감에는 운영자의 손실 가능성이 있다.

report의 gross는 취소를 반영한 잠정 총액, margin은 회원 몫을 뺀 비용 전 몫, bank는 대조한 입금이다. 월별 publisher_after_member_rewards_before_overhead는 해당 월 입금에서 그 명세의 회원 보상을 뺀 값이다. hosting, 외부 송금 수수료, 세금 등은 별도로 차감한다. net_cash_flow는 입출금 시점 차이도 포함한다.

## 검증과 보관

~~~sh
python3 -m unittest -v
~~~

데모와 실서비스 장부 파일은 분리된다. 다른 앱 ID의 DB는 열리지 않는다. macOS 기본 폴더는 ~/Library/Application Support/StudyDeskPublisher 다. 백업은 모든 프로세스를 종료한 뒤 데이터 폴더 전체를 복사하거나 SQLite 백업 기능을 사용한다. 출금 이메일과 개인 접속 코드를 운영자 로그에 남기지 않는다.

공식 자료

- 설문 벽, 회원 식별자, 서명과 포스트백 등록. [CPX 연동 문서](https://cpx-research.com/en/doc.php)
- 등록 시 개발 중인 프로젝트에 요구하는 정보. [게시자 등록](https://publisher.cpx-research.com/index.php?page=register)
- 정산 §4, 이용자 유입·동의 §5.2. [게시자 약관](https://cpx-research.com/en/terms.php)
- 데이터 처리와 참여 규정. [CPX 개인정보 안내](https://cpx-research.com/en/privacy.php) · [참여자 약관](https://cpx-research.com/en/terms-user.php)
- 영국 학생 체류 조건 ST 26.5. [Home Office Appendix Student](https://www.gov.uk/guidance/immigration-rules/immigration-rules-appendix-student)
