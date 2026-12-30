'use strict';
const test = require('node:test');
const assert = require('node:assert');
const S = require('../src/sim.js');

const rng = (seed = 3) => () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const game = (save) => { const g = S.createGame(save, rng()); g.nextCustomer = 999; g.plan = []; return g; };
const run = (g, seconds) => { for (let t = 0; t < seconds - 1e-9; t += 0.05) S.tick(g, 0.05); };
const hold = (g, step) => S.raidStep(g, step, S.STEP_SECONDS);
const stock = (g, n, filling = 'pat') => { for (let i = 0; i < n; i++) g.rack.push({ id: ++g.seq, filling, quality: 1, grade: 'perfect', warm: 1, done: [1, 1] }); };

test('예정 시각이 되면 이벤트가 열리고, 고르면 닫힌다', () => {
  const g = game();
  g.plan = [{ at: 2, id: 'haggle' }];
  run(g, 3);
  assert.equal(g.event.id, 'haggle');
  assert.ok(S.choose(g, 'explain').ok);
  assert.equal(g.event, null);
});

test('대답을 안 하면 시간 초과로 평판이 깎인다', () => {
  const g = game();
  S.startEvent(g, 'haggle');
  run(g, 30);
  assert.equal(g.event, null);
  assert.ok(g.rep < 50);
});

test('덤 주기는 진열대에 붕어빵이 있어야 고를 수 있다', () => {
  const g = game();
  S.startEvent(g, 'haggle');
  assert.equal(S.choose(g, 'extra').ok, false);
  stock(g, 1);
  assert.ok(S.choose(g, 'extra').ok);
  assert.equal(g.rack.length, 0);
});

test('맞받아치면 평판이, 원칙 설명하면 평판이 덜 상한다', () => {
  const a = game(), b = game();
  for (const g of [a, b]) S.startEvent(g, 'haggle');
  S.choose(a, 'fight'); S.choose(b, 'explain');
  assert.ok(b.rep > a.rep);
});

test('텃세: 붕어빵을 건네며 인사하면 이웃이 되고, 싸우면 틀어진다', () => {
  const a = game(), b = game();
  stock(a, 2);
  for (const g of [a, b]) S.startEvent(g, 'turf1');
  S.choose(a, 'greet'); S.choose(b, 'fight');
  assert.ok(a.ally > 0);
  assert.ok(b.ally < 0);
});

test('이웃이 되면 저장되고, 단속 때 시간을 더 벌어 준다', () => {
  const g = game();
  g.ally = 2;
  const next = game(S.save(g));
  assert.equal(next.ally, 2);
  const stranger = game();
  S.startEvent(next, 'raid'); S.startEvent(stranger, 'raid');
  assert.ok(next.raid.left > stranger.raid.left);
});

test('단속: 세 가지를 다 하면 숨고, 잠시 뒤 다시 연다', () => {
  const g = game();
  stock(g, 2);
  S.startEvent(g, 'raid');
  for (const step of ['gas', 'cover', 'tarp']) assert.ok(hold(g, step).ok);
  assert.equal(g.raid.phase, 'hidden');
  run(g, 12);
  assert.equal(g.raid, null);
  assert.equal(g.rack.length, 2);
  assert.equal(g.stats.fine, 0);
});

test('단속: 못 접으면 과태료를 내고 진열대를 잃는다', () => {
  const g = game();
  g.money = 30000; stock(g, 3);
  S.startEvent(g, 'raid');
  run(g, 20);
  assert.equal(g.raid, null);
  assert.equal(g.money, 30000 - S.FINE);
  assert.equal(g.rack.length, 0);
});

test('가스를 잠그면 붕어빵이 더 익지 않고, 숨은 동안 손님은 기다린다', () => {
  const g = game();
  S.pour(g, 0, 0.55); S.addFilling(g, 0, 'pat'); S.pour(g, 0, 0.55); S.flip(g, 0);
  g.customers = [{ id: 9, want: { pat: 1, cream: 0 }, patience: 30, max: 30 }];
  S.startEvent(g, 'raid');
  hold(g, 'gas');
  const done = g.moulds[0].done[0];
  hold(g, 'cover'); hold(g, 'tarp');
  run(g, 5);
  assert.equal(g.moulds[0].done[0], done);
  assert.equal(g.customers[0].patience, 30);
  assert.equal(S.serve(g, 9).ok, false);
});

test('사정하기: 처음이고 평판이 좋으면 계도로 끝난다', () => {
  const g = game();
  g.rep = 70; g.money = 30000;
  S.startEvent(g, 'raid');
  assert.ok(S.raidStep(g, 'plead').ok);
  assert.equal(g.raid, null);
  assert.equal(g.money, 30000);
  S.startEvent(g, 'raid');
  S.raidStep(g, 'plead');
  assert.equal(g.money, 30000 - S.FINE);
});

test('거리가게 허가를 받으면 단속이 그냥 지나간다', () => {
  const g = game({ gear: { permit: 1 } });
  g.money = 30000;
  S.startEvent(g, 'raid');
  assert.equal(g.raid, null);
  assert.equal(g.money, 30000);
});

test('날마다 일정이 있고, 첫날에도 진상과 단속이 온다', () => {
  const ids = (day) => S.createGame({ day }, rng()).plan.map((p) => p.id);
  assert.ok(ids(1).includes('haggle') && ids(1).includes('raid'));
  assert.ok(ids(2).includes('turf1'));
  for (let d = 1; d < 12; d++) for (const p of S.createGame({ day: d }, rng(d + 1)).plan) assert.ok(p.id === 'raid' || S.EVENTS[p.id], p.id);
});

test('하루가 끝나면 열려 있던 이벤트와 단속은 정리된다', () => {
  const g = game();
  g.time = S.DAY_SECONDS - 0.1;
  S.startEvent(g, 'raid');
  run(g, 0.5);
  assert.equal(g.over, true);
  assert.equal(g.raid, null);
});

test('줄 선 손님끼리는 얼굴이 겹치지 않는다', () => {
  for (let seed = 1; seed < 30; seed++) {
    const g = S.createGame({ day: 3 }, rng(seed));
    g.plan = [];
    run(g, 40);
    const looks = g.customers.map((c) => c.look);
    assert.equal(new Set(looks).size, looks.length, `seed ${seed}: ${looks}`);
  }
});

test('돈이 모자라면 실제로 나간 만큼만 정산에 적힌다', () => {
  const g = game();
  g.money = 200;
  S.startEvent(g, 'refund');
  S.choose(g, 'money');
  assert.equal(g.money, 0);
  assert.equal(g.stats.extra, -200);
});

test('단속 동작은 누르고 있는 시간만큼 진행되고, 중간에 떼면 이어서 한다', () => {
  const g = game();
  S.startEvent(g, 'raid');
  S.raidStep(g, 'gas', 1);
  assert.ok(!g.raid.done.gas);
  S.raidStep(g, 'gas', S.STEP_SECONDS - 1);
  assert.ok(g.raid.done.gas);
});

test('덮어 둔 진열대는 걸려도 압수되지 않는다', () => {
  const g = game();
  g.money = 30000; stock(g, 3);
  S.startEvent(g, 'raid');
  hold(g, 'cover');
  run(g, 20);
  assert.equal(g.money, 30000 - S.FINE);
  assert.equal(g.rack.length, 3);
});

test('손님을 상대하는 동안엔 손이 묶이고, 붕어빵은 계속 익는다', () => {
  const g = game();
  S.pour(g, 0, 0.55); S.addFilling(g, 0, 'pat'); S.pour(g, 0, 0.55); S.flip(g, 0);
  S.startEvent(g, 'haggle');
  S.choose(g, 'explain');
  assert.equal(S.flip(g, 0).ok, false);
  assert.equal(S.takeOut(g, 0).ok, false);
  assert.equal(S.pour(g, 1, 0.5).ok, false);
  const done = g.moulds[0].done[0];
  run(g, 8);
  assert.ok(g.moulds[0].done[0] > done);
  assert.ok(S.flip(g, 0).ok);
});

test('어떤 선택도 다른 선택보다 모든 면에서 낫지 않다', () => {
  const axes = (c) => [-(c.fish || 0), c.money || 0, -(c.busy || 0), c.rep || 0, c.ally || 0];
  for (const [id, ev] of Object.entries(S.EVENTS)) {
    for (const a of ev.choices) for (const b of ev.choices) {
      if (a === b) continue;
      const x = axes(a), y = axes(b);
      assert.ok(!(x.every((v, i) => v >= y[i]) && x.some((v, i) => v > y[i])), `${id}: ${a.id} 가 ${b.id} 보다 무조건 낫다`);
    }
  }
});

test('교환해 줄 때는 가장 따뜻한 것을 주고, 식은 것뿐이면 고를 수 없다', () => {
  const g = game();
  stock(g, 2);
  g.rack[0].warm = 0.1; g.rack[1].warm = 0.2;
  S.startEvent(g, 'refund');
  assert.equal(S.choose(g, 'swap').ok, false);
  g.rack[1].warm = 0.9;
  assert.ok(S.choose(g, 'swap').ok);
  assert.deepEqual(g.rack.map((f) => f.warm), [0.1]);
});

test('사건 일정은 시각 순서다', () => {
  for (let d = 1; d < 20; d++) {
    const at = S.createGame({ day: d, ally: -4 }, rng(d + 1)).plan.map((p) => p.at);
    assert.deepEqual(at, [...at].sort((a, b) => a - b), `day ${d}`);
  }
});
