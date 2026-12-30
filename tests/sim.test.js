'use strict';
const test = require('node:test');
const assert = require('node:assert');
const S = require('../src/sim.js');

const rng = (seed = 1) => () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const game = (save) => S.createGame(save, rng(7));
const run = (g, seconds) => { for (let t = 0; t < seconds; t += 0.05) S.tick(g, 0.05); };
const fill = (g, i, filling = 'pat') => {
  S.pour(g, i, 0.55); S.addFilling(g, i, filling); S.pour(g, i, 0.55);
};
const bake = (g, i, first, second) => {
  assert.ok(S.flip(g, i).ok); run(g, first);
  S.flip(g, i); run(g, second);
};

test('틀 순서를 어기면 거절하고 이유를 알려준다', () => {
  const g = game();
  assert.equal(S.addFilling(g, 0, 'pat').ok, false);
  assert.equal(S.flip(g, 0).ok, false);
  assert.equal(S.takeOut(g, 0).ok, false);
  assert.match(S.addFilling(g, 0, 'pat').why, /반죽/);
});

test('덮개 반죽 없이는 뚜껑을 닫을 수 없다', () => {
  const g = game();
  S.pour(g, 0, 0.55); S.addFilling(g, 0, 'pat');
  assert.equal(S.flip(g, 0).ok, false);
});

test('중불에서 양면을 알맞게 구우면 완벽 등급이고 진열대에 올라간다', () => {
  const g = game();
  fill(g, 0); bake(g, 0, 8, 7);
  const r = S.takeOut(g, 0);
  assert.equal(r.grade, 'perfect');
  assert.equal(g.rack.length, 1);
  assert.equal(g.moulds[0].stage, 'empty');
});

test('너무 빨리 꺼내면 덜 익음, 오래 두면 탐. 둘 다 버린다', () => {
  const g = game();
  fill(g, 0); S.flip(g, 0); run(g, 2);
  assert.equal(S.takeOut(g, 0).grade, 'raw');
  fill(g, 1); S.flip(g, 1); run(g, 30);
  assert.equal(S.takeOut(g, 1).grade, 'burnt');
  assert.equal(g.rack.length, 0);
  assert.equal(g.stats.wasted, 2);
});

test('센 불은 약불보다 빨리 익는다', () => {
  const a = game(), b = game();
  S.setHeat(a, 0); S.setHeat(b, 2);
  for (const g of [a, b]) { fill(g, 0); S.flip(g, 0); run(g, 5); }
  assert.ok(b.moulds[0].done[0] > a.moulds[0].done[0] * 1.5);
});

test('주문을 채울 수 있을 때만 팔리고, 돈이 오른다', () => {
  const g = game();
  g.customers = [{ id: 1, want: { pat: 1, cream: 0 }, patience: 30, max: 30 }];
  g.nextCustomer = 999;
  assert.equal(S.serve(g, 1).ok, false);
  fill(g, 0); bake(g, 0, 8, 7); S.takeOut(g, 0);
  const before = g.money;
  const r = S.serve(g, 1);
  assert.ok(r.ok);
  assert.ok(g.money >= before + S.PRICE.pat);
  assert.equal(g.rack.length, 0);
  assert.equal(g.customers.length, 0);
});

test('손님은 참을성이 바닥나면 간다', () => {
  const g = game();
  g.customers = [{ id: 1, want: { pat: 1, cream: 0 }, patience: 1, max: 1 }];
  g.nextCustomer = 999;
  run(g, 2);
  assert.equal(g.customers.length, 0);
  assert.equal(g.stats.lost, 1);
});

test('식은 붕어빵은 값이 덜 나간다', () => {
  const g = game();
  assert.ok(S.value({ filling: 'pat', quality: 1, warm: 0 }) < S.value({ filling: 'pat', quality: 1, warm: 1 }));
});

test('하루가 끝나면 정산하고 더 진행하지 않는다', () => {
  const g = game();
  run(g, S.DAY_SECONDS + 1);
  assert.equal(g.over, true);
  const money = g.money;
  run(g, 5);
  assert.equal(g.money, money);
  assert.equal(S.pour(g, 0, 0.5).ok, false);
});

test('장비는 돈이 있을 때만 사고, 틀이 늘어난다', () => {
  const g = game();
  g.money = 0;
  assert.equal(S.buy(g, 'mould').ok, false);
  g.money = 100000;
  const n = g.moulds.length;
  assert.ok(S.buy(g, 'mould').ok);
  assert.equal(g.moulds.length, n + 1);
});

test('망가진 저장 데이터는 새 게임으로 시작한다', () => {
  for (const bad of [null, 'x', { money: 'NaN' }, { day: -3, money: -1, gear: { mould: 99 } }]) {
    const g = game(bad);
    assert.ok(g.day >= 1 && Number.isFinite(g.money) && g.money >= 0);
    assert.ok(g.moulds.length >= 4 && g.moulds.length <= 6);
  }
});

// 균형: 착실한 봇은 흑자, 가만히 있으면 0원
function playDay(g) {
  let t = 0;
  const since = g.moulds.map(() => 0);
  while (!g.over) {
    S.tick(g, 0.1); t += 0.1;
    if (Math.round(t * 10) % 5) continue; // 0.5초마다 한 동작
    if (g.raid) for (const s of ['gas', 'cover', 'tarp']) S.raidStep(g, s, 0.5);
    if (g.event) S.choose(g, S.EVENTS[g.event.id].choices[0].id);
    if (g.raid) continue;
    for (const c of [...g.customers]) S.serve(g, c.id);
    const done = g.moulds.findIndex((m, i) => m.stage === 'closed' && m.flips === 1 && t - since[i] > 7);
    const turn = g.moulds.findIndex((m, i) => m.stage === 'closed' && m.flips === 0 && t - since[i] > 8);
    const empty = g.moulds.findIndex((m) => m.stage === 'empty');
    if (done >= 0) S.takeOut(g, done);
    else if (turn >= 0) { S.flip(g, turn); since[turn] = t; }
    else if (empty >= 0 && g.rack.length < 8) {
      fill(g, empty, g.rack.filter((f) => f.filling === 'cream').length < 2 ? 'cream' : 'pat');
      S.flip(g, empty); since[empty] = t;
    }
  }
}

test('착실하게 구우면 흑자, 손 놓으면 단속 과태료만 문다', () => {
  const good = game(), idle = game();
  const start = good.money;
  playDay(good);
  run(idle, S.DAY_SECONDS + 1);
  assert.ok(good.stats.served >= 8, `served ${good.stats.served}`);
  // 사건(진상, 단속)에 뺏기는 시간을 감안한 하루 최소 순이익
  assert.ok(good.money - start > 3000, `profit ${good.money - start}`);
  assert.equal(idle.money, start - S.FINE);
});
