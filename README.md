# 겨울 붕어빵 노점

붕어빵을 굽고, 진상과 텃세와 단속을 넘기며 장사하는 웹게임.

## 실행
`index.html`을 더블클릭. 설치나 빌드는 필요 없다.

## 하는 법
1. 반죽 도구로 틀을 꾹 눌러 붓고, 팥이나 슈크림을 넣고, 반죽으로 덮는다.
2. 뒤집개로 닫는다. 노릇한 냄새가 나면 한 번 더 눌러 뒤집는다.
3. 반대쪽도 노릇해지면 꺼내기. 손님을 눌러 건넨다.
4. 진상·텃세 사장은 선택지를 골라 넘긴다. 단속이 뜨면 세 버튼을 꾹 눌러 접는다.

키보드: `1`~`5` 도구, `Tab` 틀 이동, `Space` 사용.

## 개발
```
node --test tests/*.test.js
```

| 파일 | 내용 |
|---|---|
| `src/sim.js` | 게임 규칙 (DOM 없음) |
| `src/events.js` | 사건과 선택지 데이터 |
| `src/ui.js`, `src/style.css` | 화면과 입력 |
| `src/art.js`, `assets/` | 렌더한 그림 |
| `tools/render.py`, `tools/people.py` | Blender 렌더 스크립트 (인물은 MakeHuman CC0 에셋 사용) |

기획은 [PRODUCT.md](PRODUCT.md), 디자인은 [DESIGN.md](DESIGN.md).
