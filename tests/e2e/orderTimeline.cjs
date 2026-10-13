// Unit test for the pure chat timeline ordering used by the console web UI.
// Run: node tests/e2e/orderTimeline.cjs
const assert = require('node:assert/strict');
const path = require('node:path');
const { orderTimeline } = require(path.join(__dirname, '..', '..', 'ui', 'console', 'web', 'timeline.js'));

const ids = messages => messages.map(message => message.message_id);

// (a) plain chronological order, one row per item, user + role interleaved
const chronological = [
  {message_id: "m3", actor_id: "dev.pm", role_id: "dev.pm", reply: "done", created_at: "2026-01-01T00:00:30Z", turn_complete: true},
  {message_id: "m1", actor_id: "user", content: "start", created_at: "2026-01-01T00:00:00Z"},
  {message_id: "m2", actor_id: "system", content: "assigned to dev.pm", created_at: "2026-01-01T00:00:10Z"},
];
assert.deepEqual(ids(orderTimeline(chronological)), ["m1", "m2", "m3"], "plain chronological order");
assert.equal(orderTimeline(chronological).length, 3, "one row per item, nothing merged");

// (b) an unfinished earlier role message defers a later overlapping one
const interleaved = [
  {message_id: "a", actor_id: "dev.pm", role_id: "dev.pm", reply: "streaming pm", created_at: "2026-01-01T00:00:00Z", turn_complete: false, turn_id: "t1"},
  {message_id: "b", actor_id: "dev.qa", role_id: "dev.qa", reply: "qa starts", created_at: "2026-01-01T00:00:05Z", turn_id: "t2"},
];
assert.deepEqual(ids(orderTimeline(interleaved)), ["a", "b"], "earlier unfinished role shown first, later deferred");
const tightInterleave = [
  {message_id: "a", actor_id: "dev.pm", role_id: "dev.pm", reply: "pm", created_at: "2026-01-01T00:00:00Z", turn_complete: false},
  {message_id: "b", actor_id: "dev.qa", role_id: "dev.qa", reply: "qa", created_at: "2026-01-01T00:00:01Z", turn_complete: true},
  {message_id: "u", actor_id: "user", content: "note", created_at: "2026-01-01T00:00:02Z"},
];
assert.deepEqual(ids(orderTimeline(tightInterleave)).slice(0, 2), ["a", "b"], "deferred role flushes in order, not reversed");

// (c) once the earlier role message is complete the later appears in time order
const resolved = interleaved.map(message => message.message_id === "a" ? {...message, turn_complete: true} : message);
assert.deepEqual(ids(orderTimeline(resolved)), ["a", "b"], "later role appears once earlier is complete");

// (d) deterministic tiebreak for identical timestamps
const tied = [
  {message_id: "z", actor_id: "user", content: "z", created_at: "2026-01-01T00:00:00Z"},
  {message_id: "a", actor_id: "user", content: "a", created_at: "2026-01-01T00:00:00Z"},
];
assert.deepEqual(ids(orderTimeline(tied)), ["a", "z"], "tiebreak by message_id");
assert.deepEqual(ids(orderTimeline([...tied].reverse())), ["a", "z"], "deterministic regardless of input order");

// empty / missing input is safe
assert.deepEqual(orderTimeline([]), [], "empty input");
assert.deepEqual(orderTimeline(undefined), [], "missing input");
console.log("orderTimeline: all assertions passed");

// (e) a turn block carries its own system syncs before the next turn begins
const blockWithNotices = [
  {message_id: "u1", actor_id: "user", content: "改一下导航", created_at: "2026-01-01T00:00:00Z"},
  {message_id: "s1", actor_id: "system", actor_type: "system", content: "已分派给 @dev.engineer", created_at: "2026-01-01T00:00:01Z", turn_id: "t1"},
  {message_id: "r1", actor_id: "dev.engineer", role_id: "dev.engineer", reply: "结论", created_at: "2026-01-01T00:00:02Z", turn_id: "t1", turn_complete: false},
  {message_id: "s2", actor_id: "system", actor_type: "system", content: "Child 进展", created_at: "2026-01-01T00:00:03Z", turn_id: "t1"},
  {message_id: "u2", actor_id: "user", content: "继续", created_at: "2026-01-01T00:00:04Z"},
];
assert.deepEqual(ids(orderTimeline(blockWithNotices)), ["u1", "s1", "r1", "s2", "u2"],
  "turn block keeps its system syncs, user rows flush it");

// (f) an overlapping later turn waits for the earlier turn to become cuttable
const overlapping = [
  {message_id: "u1", actor_id: "user", content: "A", created_at: "2026-01-01T00:00:00Z"},
  {message_id: "s1", actor_id: "system", actor_type: "system", content: "assigned t1", created_at: "2026-01-01T00:00:01Z", turn_id: "t1"},
  {message_id: "r1", actor_id: "dev.pm", role_id: "dev.pm", reply: "pm working", created_at: "2026-01-01T00:00:02Z", turn_id: "t1", turn_complete: false},
  {message_id: "u2", actor_id: "user", content: "B", created_at: "2026-01-01T00:00:03Z"},
  {message_id: "s2", actor_id: "system", actor_type: "system", content: "assigned t2", created_at: "2026-01-01T00:00:04Z", turn_id: "t2"},
  {message_id: "r2", actor_id: "dev.engineer", role_id: "dev.engineer", reply: "eng working", created_at: "2026-01-01T00:00:05Z", turn_id: "t2", turn_complete: true},
  {message_id: "s3", actor_id: "system", actor_type: "system", content: "eng progress", created_at: "2026-01-01T00:00:06Z", turn_id: "t2"},
];
assert.deepEqual(ids(orderTimeline(overlapping)), ["u1", "s1", "r1", "u2", "s2", "r2", "s3"],
  "unfinished earlier turn still shows its own block; the next turn stays contiguous");
const resolvedTurn = overlapping.map(message => message.message_id === "r1" ? {...message, turn_complete: true} : message);
assert.deepEqual(ids(orderTimeline(resolvedTurn)), ["u1", "s1", "r1", "u2", "s2", "r2", "s3"],
  "a cuttable turn keeps every row exactly once");

// (g) deferred rows are flushed in chronological order, never reversed
const twoDeferred = [
  {message_id: "a", actor_id: "dev.pm", role_id: "dev.pm", reply: "pm", created_at: "2026-01-01T00:00:00Z", turn_id: "t1", turn_complete: false},
  {message_id: "b", actor_id: "dev.qa", role_id: "dev.qa", reply: "qa", created_at: "2026-01-01T00:00:01Z", turn_id: "t2", turn_complete: true},
  {message_id: "c", actor_id: "dev.infra", role_id: "dev.infra", reply: "infra", created_at: "2026-01-01T00:00:02Z", turn_id: "t3", turn_complete: true},
  {message_id: "u", actor_id: "user", content: "note", created_at: "2026-01-01T00:00:03Z"},
];
assert.deepEqual(ids(orderTimeline(twoDeferred)), ["a", "b", "c", "u"], "deferred rows keep chronological order");

// (h) every input row is emitted exactly once
for (const scenario of [blockWithNotices, overlapping, twoDeferred, interleaved]) {
  const out = ids(orderTimeline(scenario));
  assert.equal(new Set(out).size, out.length, "no duplicate rows");
  assert.equal(out.length, scenario.length, "no dropped rows");
}
// (i) a user row keeps its own row even when actor_id is the real requester identity.
// The persisted user message carries the requester id (not the literal "user"), so a classifier
// that denies on actor_id alone misread every human message as a role reply. The explicit
// actor_type, or the absence of a role_id, is what decides.
const realRequester = [
  {message_id: "u", actor_id: "local-owner", role_id: "", content: "请梳理重点", created_at: "2026-01-01T00:00:00Z", turn_id: "t1"},
  {message_id: "s", actor_id: "system", actor_type: "system", content: "已分派给 @dev.pm", created_at: "2026-01-01T00:00:01Z", turn_id: "t1"},
  {message_id: "r", actor_id: "dev.pm", role_id: "dev.pm", reply: "当前重点是…", created_at: "2026-01-01T00:00:02Z", turn_id: "t1", turn_complete: true},
];
assert.deepEqual(ids(orderTimeline(realRequester)), ["u", "s", "r"], "user identity is not a role id");
assert.equal(require(path.join(__dirname, '..', '..', 'ui', 'console', 'web', 'timeline.js')).isRoleMessage(realRequester[0]), false,
  "a requester row must not be classified as a role reply");
assert.equal(require(path.join(__dirname, '..', '..', 'ui', 'console', 'web', 'timeline.js')).isRoleMessage(realRequester[2]), true,
  "a role reply is still a role message");

console.log("orderTimeline: block + delegation assertions passed");
