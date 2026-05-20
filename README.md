# 전남친의 강아지

강아지 사진 3장을 `gpt-image-2`에 reference image로 넣고, 바탕화면 펫용 4x2 스프라이트 시트를 뽑는 로컬 프론트입니다.

## 실행

1. `.env.example`을 `.env`로 복사하고 `OPENAI_API_KEY`를 채웁니다.
2. `전남친.bat` 또는 `run.bat`를 실행합니다.
3. 브라우저가 자동으로 열리면 이미지 3장을 넣고 `8행동 만들기`를 누릅니다.

배치 파일 자체는 Windows `cmd` 인코딩 문제를 피하려고 ASCII만 사용합니다. 시작 배너는 Python이 컬러 ASCII 아트로 출력합니다.

API 키는 화면에서도 입력할 수 있습니다. `저장`을 체크하면 `%APPDATA%\ex-bf-dog\config.json`에 저장됩니다.

## 입력 조건

- 이미지 수: 정확히 3장
- 이미지 크기: 업로드하면 긴 변 500px 기준으로 자동 리사이즈
- 파일 크기: 리사이즈 후 각 3MB 이하
- 지원 형식: PNG, JPG, WebP

## 설정

`.env`에서 바꿀 수 있습니다.

```env
OPENAI_API_KEY=sk-...your_key_here...
EX_BF_DOG_IMAGE_MODEL=gpt-image-2
EX_BF_DOG_OUTPUT_SIZE=1536x1024
EX_BF_DOG_IMAGE_QUALITY=low
EX_BF_DOG_PORT=8787
```

생성 이미지는 `%APPDATA%\ex-bf-dog\outputs`에도 저장됩니다.
