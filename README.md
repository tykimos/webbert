# 웹베어트 (WebBeart) - AI 어시스턴트 브라우저

웹베어트는 AI가 실시간으로 웹 브라우징을 도와주는 스마트 브라우저입니다.

## 주요 기능

- 🐻 AI 어시스턴트 '웹베어트'가 웹 브라우징을 실시간으로 지원
- 💬 자연스러운 한국어 대화로 웹 컨트롤
- 🔍 스마트 검색 및 네비게이션
- 🎯 웹 요소 하이라이팅
- 🖱️ AI 기반 클릭 및 스크롤 제어
- 📸 스크린샷 분석 (Vision 모델)

## 설치 방법

### 1. 필요 패키지 설치

```bash
pip install -r requirements.txt
```

### 2. OpenAI API 키 설정

`.env` 파일을 생성하고 API 키를 추가하세요:

```bash
cp .env.example .env
# .env 파일을 열어서 YOUR_API_KEY_HERE를 실제 API 키로 변경
```

또는 환경 변수로 설정:

```bash
export OPENAI_API_KEY="your-api-key-here"
```

### 3. 실행

```bash
python assi_browser_overlay.py
```

## 사용 방법

### 대화 예시

- "유튜브 보여줘" - YouTube로 이동
- "사오펑 아이언" → "유튜브에서 검색해줘" - 컨텍스트 기반 검색
- "첫 번째 영상 클릭해줘" - 검색 결과 클릭
- "스크롤 다운" - 페이지 스크롤
- "로그인 버튼 어디 있어?" - 요소 하이라이팅

### 주요 명령어

- **네비게이션**: 웹사이트 이름을 말하면 자동으로 이동
- **검색**: "검색해줘", "유튜브에서 찾아줘" 등
- **클릭**: "클릭해줘", "눌러줘", "재생해줘"
- **스크롤**: "스크롤 다운", "위로 스크롤"
- **하이라이팅**: "어디 있어?", "보여줘"

## 기술 스택

- Python 3.x
- PyQt6 & PyQt6-WebEngine
- OpenAI GPT-4 API
- JavaScript injection for web interaction

## 라이선스

MIT License

## 개발자

- GitHub: [@tykimos](https://github.com/tykimos)
- 어시웍스 (AssiWorks)

---

Made with ❤️ by 어시웍스