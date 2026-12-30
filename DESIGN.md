# 디자인

**장면:** 눈 내리는 겨울 저녁 골목의 붕어빵 노점. 휴대폰을 세로로 든 사람이 3~10분 논다.

## 색
| 이름 | 값 | 쓰는 곳 |
|---|---|---|
| 천막 주황 | `#d9560b` / `#a93c05` | 차양, 닫은 천막, 주 버튼 |
| 밤 | `#16223a` | 거리 |
| 함석 | `#b9c0c4` | 진열대, 작업대 |
| 무쇠 | `#1c1a19` | 틀, 선택된 도구 |
| 종이 | `#f4ead2` | 말풍선, 안내문, 영수증 |
| 가스불 | `#5b9bff` | 익는 중인 틀, 포커스 |

## 글꼴
제목·버튼은 간판체 `Do Hyeon`, 본문은 시스템 고딕.

## 그림
모두 `tools/render.py`로 Blender 4.5 Cycles에서 렌더한다. 음식은 코드로 만든 메시, 인물은 MakeHuman(MPFB) 인체와 CC0 에셋에 누빔 패딩·스카프·모자를 직접 모델링해 입힌다.

```
blender -b -P tools/render.py -- food people street tarp
```

`people` 그룹만 준비가 필요하다: Blender 확장 `mpfb` 설치 후 [makehuman_system_assets](https://files.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip)(CC0)를 MPFB 사용자 데이터 폴더에 풀기.

## 원칙
- 익힘은 색, 냄새 문구, 김 색, 지글 소리로 동시에 알린다. 색만으로 구분하지 않는다.
- 사건 패널은 거리 위에만 뜬다. 틀은 계속 만질 수 있다.
- 천막을 내리는 순간이 가장 큰 연출이다. 다른 움직임은 작게 둔다.
- `prefers-reduced-motion`이면 움직임을 끈다.
