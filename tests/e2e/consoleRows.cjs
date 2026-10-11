// Node harness for conversationRows: it loads timeline.js and app.js exactly as the browser
// does, then renders a real /api/snapshot payload into chat rows.
//   node tests/e2e/consoleRows.cjs <snapshot.json>
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const WEB = path.join(__dirname, '..', '..', 'ui', 'console', 'web');
global.window = {};
require(path.join(WEB, 'timeline.js'));
const { orderTimeline, isRoleMessage, isSystemMessage } = global.window;

function loadConversationRows() {
  const source = fs.readFileSync(path.join(WEB, 'app.js'), 'utf8');
  const start = source.indexOf('function conversationRows(');
  if (start < 0) throw new Error('conversationRows not found in app.js');
  const body = source.slice(start, source.indexOf('\n}\n', start) + 3);
  return vm.runInThisContext('(function (isRoleMessage, isSystemMessage) { return ' + body + '; })')(
    isRoleMessage, isSystemMessage);
}

function renderRows(snapshot) {
  const rows = orderTimeline(loadConversationRows()(snapshot));
  return rows.map(message => {
    const card = message.role_card;
    if (card) return {kind: 'role', role_id: card.role_id, phase: card.phase, reply: card.reply,
                      task_id: card.task_id, model: card.model, route_reason: card.route_reason};
    if (isSystemMessage(message)) return {kind: 'system', content: message.content};
    return {kind: 'user', content: message.content, state: message.state};
  });
}

module.exports = { renderRows };

if (require.main === module) {
  const snapshot = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  for (const row of renderRows(snapshot)) console.log(JSON.stringify(row));
}
