# 휴대폰에서 사용하기

**안드로이드 폰이면 앱(APK)을 권합니다.** 서버나 PC 없이 폰에서 바로 조사하고, 화면도 폰에 맞춰져 있습니다. → [android/README.md](android/README.md)

아이폰이거나 앱을 설치하지 않으려면, 휴대폰 브라우저(Chrome·Safari)로 웹 앱에 접속하세요. 상황에 맞는 방법을 하나 고르세요.

| 방법 | PC 켜 둬야 함 | 집 밖(LTE·5G)에서 | 난이도 |
|---|---|---|---|
| 안드로이드 앱 (APK) | 아니요 | 됨 | 설치만 하면 됨 |
| A. 같은 Wi-Fi에서 QR로 접속 | 예 | 안 됨 | 가장 쉬움 |
| B. Tailscale(개인 VPN) | 예 | 됨 | 쉬움 |
| C. Streamlit Community Cloud 배포 | 아니요 | 됨 | 보통 |

**어떤 방법이든 먼저 비밀번호를 거세요.** `.env` 파일(클라우드는 Secrets)에 한 줄 추가합니다.

```ini
APP_PASSWORD=원하는_비밀번호
```

비밀번호가 없으면 접속 주소를 아는 사람 누구나 내 API 한도를 쓸 수 있습니다.

---

## A. 같은 Wi-Fi에서 QR로 접속 (집·사무실)

1. **처음 한 번만** `allow_phone_access.bat`을 실행합니다. 관리자 권한 창에서 "예"를 누릅니다.
   - Windows 방화벽에 8501 포트를 '개인 네트워크'에서만 허용하는 규칙을 추가합니다.
   - 현재 네트워크가 '공용'으로 되어 있으면 '개인'으로 바꿀지 묻습니다. **내 집·회사처럼 믿을 수 있는 네트워크일 때만 Y**를 누르세요. 카페·공항 같은 공용 Wi-Fi에서는 N을 누르세요.
2. `run_windows.bat`로 앱을 실행합니다.
3. 앱 왼쪽 위 화살표(사이드바) → **📱 휴대폰에서 열기**를 엽니다.
4. 휴대폰을 PC와 **같은 공유기**의 Wi-Fi에 연결하고 카메라로 QR을 찍습니다.

PC가 유선(랜선)으로 연결돼 있어도 같은 공유기의 Wi-Fi라면 접속됩니다. PC가 절전 모드로 들어가면 접속이 끊깁니다.

## B. Tailscale: 밖에서도 내 PC에 접속 (PC는 켜 둠)

Tailscale은 내 기기끼리만 연결되는 개인 VPN입니다. 인터넷에 앱을 공개하지 않아 포트 포워딩보다 안전합니다.

1. https://tailscale.com 에서 PC와 휴대폰에 앱을 설치하고 **같은 계정**으로 로그인합니다.
2. PC의 Tailscale 아이콘에서 PC 주소(`100.x.x.x`)를 확인합니다.
3. PC에서 `run_windows.bat`로 앱을 실행합니다.
4. 휴대폰에서 Tailscale을 켠 상태로 `http://100.x.x.x:8501`을 엽니다.

열리지 않으면 Windows 방화벽에서 Tailscale 네트워크가 8501 포트를 허용하는지 확인하세요.

## C. Streamlit Community Cloud (PC를 꺼도 됨)

### 1) GitHub에 올리기

이 앱은 이미 GitHub 저장소 `naver-ai-research`에서 배포되고 있습니다. 코드를 바꾸면 `main` 브랜치에 올리기만 하면 됩니다.
`.env`, `.venv/`, `history/`는 `.gitignore`가 제외하므로 올라가지 않습니다.

### 2) 배포

1. https://share.streamlit.io/ 에 GitHub 계정으로 로그인 → **Create app**을 누릅니다.
2. 저장소, `main` 브랜치, `app.py`를 선택합니다.
3. Advanced settings → **Secrets**에 아래 내용을 붙여넣고 실제 값으로 바꿉니다.

```toml
NAVER_API_KEY_ID = "네이버_API_HUB_Client_ID"
NAVER_API_KEY = "네이버_API_HUB_Client_Secret"
GEMINI_API_KEY = "Google_Gemini_API_Key"
GEMINI_MODEL = "auto-free"
APP_PASSWORD = "앱_접속_비밀번호"
```

4. 아래 [Google 로그인](#3-google-로그인-권장)을 설정합니다. 앱이 공개(public) 상태여도 허용한 계정만 들어올 수 있습니다.
   - 비공개 앱 자리가 남아 있으면 App settings → Sharing에서 **Only specific people can view this app**을 골라도 됩니다(계정당 1개).
5. 생성된 `https://....streamlit.app` 주소를 휴대폰에서 엽니다.

클라우드 서버는 재시작하면 디스크가 초기화됩니다. 그래서 **조사 기록이 사라질 수 있습니다.** 남겨야 하는 결과는 보고서(.md)나 CSV로 내려받으세요.

### 3) Google 로그인 (권장)

한 번 로그인하면 그 브라우저에서 30일 동안 유지됩니다. 설정하면 `APP_PASSWORD`는 묻지 않습니다.

**Google에서 로그인용 키 만들기**

1. https://console.cloud.google.com/auth/overview 에서 프로젝트를 고르거나 새로 만들고, 앱 이름과 이메일을 입력합니다. 대상(Audience)은 **외부(External)**를 고릅니다.
2. **대상(Audience) → 테스트 사용자**에 내 Google 이메일을 추가합니다. 게시 상태는 '테스트' 그대로 둡니다.
3. **클라이언트(Clients) → 클라이언트 만들기**에서 유형을 **웹 애플리케이션**으로 고릅니다.
4. **승인된 리디렉션 URI**에 `https://내앱주소.streamlit.app/oauth2callback`을 넣고 만듭니다.
5. 나온 클라이언트 ID와 보안 비밀번호를 복사합니다.

**Streamlit Secrets에 넣기**

App settings → Secrets에서 기존 내용은 그대로 두고 **맨 아래**에 붙여넣습니다. `[auth]` 아래에 다른 키를 두지 마세요.

```toml
ALLOWED_EMAILS = "me@gmail.com"

[auth]
redirect_uri = "https://내앱주소.streamlit.app/oauth2callback"
cookie_secret = "길고_무작위인_값"
client_id = "....apps.googleusercontent.com"
client_secret = "...."
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
```

- `cookie_secret`은 `openssl rand -hex 32`로 만듭니다. 외울 필요가 없습니다. 바꾸면 모든 기기에서 로그아웃됩니다.
- 여러 명을 허용하려면 `ALLOWED_EMAILS = "me@gmail.com, you@gmail.com"`처럼 씁니다. 지운 사람은 바로 막힙니다.
- `ALLOWED_EMAILS`와 `[auth]` 중 하나만 있으면 앱은 열리지 않고 잠긴 채로 있습니다. **둘 다 없으면 `APP_PASSWORD`로 돌아가고, 그것도 없으면 누구나 쓸 수 있습니다.** 그래서 `APP_PASSWORD`도 남겨 두세요.
- `cloud_secrets_to_clipboard.bat`이 복사하는 내용에는 Google 로그인 설정이 없습니다. Secrets를 통째로 바꿀 때는 위 내용을 다시 붙여넣으세요.

**로그인이 안 될 때**

- `redirect_uri_mismatch`: Google에 등록한 주소와 Secrets의 `redirect_uri`가 글자 하나까지 같아야 합니다. 앱 주소를 바꿨다면 두 곳 모두 고치세요.
- `disallowed_useragent`: 카카오톡 같은 앱 안의 브라우저에서는 Google 로그인이 막힙니다. Chrome이나 Safari로 여세요.

---

## 홈 화면에 바로가기 추가

- Android Chrome: 메뉴(⋮) → **홈 화면에 추가**
- iPhone Safari: 공유 버튼 → **홈 화면에 추가**

## 휴대폰 사용 팁

- 주제를 입력하고 키보드의 **이동/검색** 키를 누르면 바로 조사가 시작됩니다.
- **말로 조사하기**의 마이크를 누르고 말한 뒤 다시 누르면 주제와 추가 요청이 채워지고 바로 조사를 시작합니다. 처음 한 번은 브라우저에서 마이크를 허용해야 합니다.
- 마이크는 https 주소(방법 C)에서만 됩니다. 방법 A·B의 `http://` 주소에서는 브라우저가 막으므로, 휴대폰 키보드의 마이크를 쓰세요.
- AI 답변은 생성되는 대로 화면에 바로 나타납니다.
- 답변 속 `[3]` 같은 번호를 누르면 해당 블로그 원문이 열립니다.
- 결과 아래 **💬 추가 질문**에서 "주말에도 돼?"처럼 이어서 물어볼 수 있습니다. 다시 검색하지 않으므로 빠르고, API 사용량도 적습니다.

## 보안 주의

- 실제 API 키를 GitHub, 코드, 채팅, 화면 캡처에 넣지 마세요.
- 공유기 포트 포워딩으로 앱을 인터넷에 직접 공개하지 마세요. 밖에서 쓰려면 B나 C를 사용하세요.
