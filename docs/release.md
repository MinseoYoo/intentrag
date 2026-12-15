# 공개 배포 준비

이 저장소의 배포 단위는 `intentrag` Python 패키지입니다. 코드 라이선스 결정은 보류 중입니다. 공개 저장소나 패키지 등록을 시작하기 전에 저작권자와 라이선스를 확정합니다.

## 로컬 패키지 검증

```sh
uv build
python -m venv /tmp/intentrag-package-check
/tmp/intentrag-package-check/bin/python -m pip install dist/intentrag-0.1.0-py3-none-any.whl
/tmp/intentrag-package-check/bin/python examples/product_chat.py
```

wheel에는 Python 패키지와 배포 메타데이터가 들어갑니다. 소스 배포본에는 README, 문서, 합성 예제가 추가됩니다. `MANIFEST.in`은 연구 스냅샷, 로컬 실행, 보고서와 파일럿 자산을 소스 배포본에서 제외합니다. 연구용 명령은 전체 작업 트리와 로컬 연구 입력이 필요합니다.

## 저장소를 공개할 때

- 후기를 담은 `runs/`, 이전 실행 캐시, 인용과 채점이 포함된 개별 연구 산출물, 인증 파일은 로컬에 보관합니다. `.gitignore`는 새 파일의 기본 추적을 제한합니다. 이미 추적한 파일이나 이전 커밋은 공개 대상 브랜치의 파일 목록 및 이력을 따로 검토합니다.
- 데이터의 재배포 권한이 확인된 자료만 공개합니다. 제품 비교 예제의 후기 두 건은 이 프로젝트를 위해 만든 합성 데이터입니다.
- 저장소와 패키지의 사용 설명은 [README](../README.md)에 있습니다. 패키지·예제의 동작은 공개 전 깨끗한 환경에서 재확인합니다.
