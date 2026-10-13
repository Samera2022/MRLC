// Pure timeline ordering for the project group chat.
//
// The chat reads like a QQ/WeChat group: one item per row, in the order a human would have
// seen it, and it must stay auditable message-by-message:
//
//   * every row is emitted exactly once, never merged and never dropped;
//   * a role's reply plus the system syncs about that same turn (assignment, delegation
//     progress, review outcome) form one *turn block*, so a turn tells its whole story
//     before the next turn begins;
//   * when two turns interleave in real time, the earlier turn wins: its block is shown
//     first and the later turn's rows are deferred until the earlier turn is "cuttable"
//     (finished, so a reader can draw a line after it). A role row that is still streaming
//     stays last inside its block, so a turn is shown as one contiguous segment;
//   * deferred rows flush in their original chronological order, never reversed.
//
// Loaded in the browser before app.js and requireable from node for tests.
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) {
    root.orderTimeline = api.orderTimeline;
    root.__mrlcOrderTimeline = api.orderTimeline;
    root.isCuttable = api.isCuttable;
    root.isRoleMessage = api.isRoleMessage;
    root.isSystemMessage = api.isSystemMessage;
  }
})(typeof window !== "undefined" ? window : null, function () {
  const NON_ROLE_ACTORS = new Set(["", "user", "system"]);
  const UNFINISHED_STATES = new Set(["STREAMING", "RUNNING", "PENDING", "QUEUED", "WAITING", "ROUTING", "ASSIGNED"]);

  function isRoleMessage(message) {
    if (!message || isSystemMessage(message)) return false;
    // The persisted actor_type is authoritative. Falling back to actor_id is wrong: a user row
    // carries the requester's real identity (not the literal "user"), so matching the id against
    // a small deny-list misclassified every human message as a role reply.
    if (message.actor === "role" || message.actor_type === "role") return true;
    if (message.actor === "user" || message.actor_type === "user") return false;
    if (message.reply) return true;
    const role = message.role_id == null ? "" : String(message.role_id);
    return role !== "" && !NON_ROLE_ACTORS.has(role);
  }

  function isSystemMessage(message) {
    if (!message) return false;
    if (message.actor_type === "system" || message.actor === "system") return true;
    return message.actor_id === "system" || message.role_id === "system";
  }

  function stampOf(raw) {
    if (raw == null || raw === "") return Number.POSITIVE_INFINITY;
    const value = typeof raw === "number" ? raw : Date.parse(raw);
    return Number.isNaN(value) ? Number.POSITIVE_INFINITY : value;
  }

  // "cuttable" means an entry is finished and safe to place before whatever followed it in
  // real time. An unfinished turn is not cuttable, so a reader is never shown the next
  // turn's rows before this one has finished telling its story.
  function isCuttable(message) {
    if (!message) return true;
    if (message.cuttable === true) return true;
    if (message.turn_complete === true) return true;
    if (message.turn_complete === false) return false;
    if (UNFINISHED_STATES.has(message.state)) return false;
    if (message.phase === "ROUTING" || message.phase === "ASSIGNED") return false;
    return true;
  }

  // systemBlock returns the turn a system notice reports on, so delegation progress joins
  // that turn's block. `null` means "not part of any role block"; an empty string means
  // "belongs to the running turn but has no explicit turn id".
  function systemBlock(message) {
    if (!message) return null;
    if (message.turn_id) return String(message.turn_id);
    if (Array.isArray(message.turn_ids) && message.turn_ids.length) return String(message.turn_ids[0]);
    if (message.causation_id) return String(message.causation_id);
    return "";
  }

  function emitSystem(entry, pending, ordered) {
    const block = systemBlock(entry.message);
    if (block === null) {
      // Standalone notice: lands in its own chronological position.
      ordered.push(entry);
      return;
    }
    if (!pending) {
      ordered.push(entry);
      return;
    }
    const anchor = pending.anchor;
    const matchingTurn = block !== "" && block === pending.key;
    // A same-turn notice is held back while its role reply is still streaming, so the
    // unfinished reply always stays last inside its own block. A notice that merely
    // arrived before the anchor belongs before it in chronological order.
    if (matchingTurn && !isCuttable(anchor.message)) pending.after.push(entry);
    else appendChronologically(pending, entry, ordered);
  }

  // appendChronologically keeps a block's non-anchor rows ordered by their real time,
  // regardless of the order we happened to classify them in.
  function appendChronologically(pending, entry, ordered) {
    const stamp = entry.stamp;
    const anchorStamp = pending.anchor.stamp;
    if (stamp <= anchorStamp) {
      ordered.push(entry);
      return;
    }
    pending.after.push(entry);
  }

  function flush(pending, ordered) {
    if (!pending) return;
    const anchor = pending.anchor;
    const after = [];
    const head = [];
    for (const entry of pending.after) {
      // Real-time order after the anchor, except an unfinished reply holds the tail so the
      // whole turn stays one contiguous, cuttable segment.
      if (isCuttable(anchor.message) && entry.stamp <= anchor.stamp) head.push(entry);
      else after.push(entry);
    }
    ordered.push(...head, anchor, ...after);
    return null;
  }

  function orderTimeline(messages) {
    const list = Array.isArray(messages) ? messages : [];
    const sorted = list
      .map((message, index) => ({ message, index, stamp: stampOf(message && message.created_at) }))
      .sort((a, b) => a.stamp - b.stamp ||
        String(a.message && a.message.message_id || "").localeCompare(String(b.message && b.message.message_id || "")) ||
        a.index - b.index);

    const ordered = [];
    let pending = null; // turn block currently being built

    for (const entry of sorted) {
      const message = entry.message;
      if (!isRoleMessage(message)) {
        if (isSystemMessage(message)) { emitSystem(entry, pending, ordered); continue; }
        // A user row always starts a fresh block.
        pending = flush(pending, ordered);
        ordered.push(entry);
        continue;
      }
      if (pending && (pending.key === message.turn_id || !isCuttable(pending.anchor.message))) {
        // Same turn, or the earlier anchor is still unfinished: defer.
        pending.after.push(entry);
        continue;
      }
      pending = flush(pending, ordered);
      pending = { key: message.turn_id || null, anchor: entry, after: [] };
    }
    flush(pending, ordered);
    return ordered.map(entry => entry.message);
  }

  return { orderTimeline, isCuttable, isRoleMessage, isSystemMessage };
});
