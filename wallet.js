'use strict';

const $ = selector => document.querySelector(selector);
const main = $('#main');
const popup = $('#popup');
const content = $('#content');
const escape = text => String(text).replaceAll('&', '&amp;').replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#39;');
const button = (action, text, style = '', id = '') =>
  `<button type="button" class="${style}" data-do="${action}" data-id="${id}">${text}</button>`;
const input = (name, title, value = '', min = 1, max = 1000000000) =>
  `<label>${title}<input type="number" inputmode="numeric" name="${name}" required
    min="${min}" max="${max}" value="${value}" placeholder="0"></label>`;
const select = (name, title, options, current = '') =>
  `<label>${title}<select name="${name}" required>${options.map(([id, text]) =>
    `<option value="${escape(id)}" ${id === current ? 'selected' : ''}>${escape(text)}</option>`).join('')}</select></label>`;
const fullName = id => id === '0' ? 'Bank' : escape(game.players[id].name);
const money = amount => escape(game.rules.symbol) + amount.toLocaleString('en-GB');
const totalDebt = id => game.debts.filter(d => d.from === id).reduce((total, d) => total + d.amount, 0);
const seats = () => Object.entries(game.players).filter(([, p]) => !p.out).map(([id, p]) => [id, p.name]);
const mySeat = () => state.banker ? game.host : state.actor;
let state, game, busy = false, toastTimer, preview, polling, deck = 'Community Chest';

function notify(text) {
  clearTimeout(toastTimer);
  $('#toast').textContent = text;
  toastTimer = setTimeout(() => { $('#toast').textContent = ''; }, 3200);
}

function dialog(title, body) {
  $('#heading').textContent = title;
  content.innerHTML = body;
  $('#error').textContent = '';
  if (!popup.open) popup.showModal();
  popup.scrollTop = 0;
}

async function request(data) {
  const sending = Boolean(data);
  if (busy || (!sending && polling)) return;
  if (sending) {
    busy = true;
    if (polling) await polling;
    data.game = game?.id || '';
    data.request ||= Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, '0')).join('');
    $('#error').textContent = '';
  }
  try {
    const response = await fetch('/api', sending ? {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)
    } : {cache: 'no-store', signal: AbortSignal.timeout(6000)});
    const result = await response.json();
    if (result.error) {
      if (popup.open) $('#error').textContent = result.error;
      else notify(result.error);
      return;
    }
    $('#status').textContent = 'Connected';
    $('#status').classList.add('live');
    if (result.plan) {
      preview = {op: 'submit', action: data.action, plan: result.plan};
      const review = result.plan.review;
      dialog('Confirm payment', `<div class="summary">${details(result.plan)}</div>
        <p>${review ? 'The banker must approve this entry.' : 'This entry will post immediately.'}</p>
        ${button('submit', review ? 'Send for approval' : 'Record payment', 'primary wide')}
        ${button('edit', 'Edit', 'wide plain')}`);
      return;
    }
    if (sending) {
      popup.close();
      notify(result.message || (data.op === 'join' ? 'Wallet connected' : 'Game started'));
    }
    if (!state || game?.id !== result.game?.id || game?.revision !== result.game?.revision ||
        state.actor !== result.actor || sending) {
      if (game?.id !== result.game?.id || state?.actor !== result.actor) popup.close();
      state = result;
      game = result.game;
      render();
    }
  } catch {
    $('#status').textContent = 'Reconnecting…';
    $('#status').classList.remove('live');
    if (sending) notify('Connection lost. Check the activity before trying again.');
  } finally {
    if (sending) busy = false;
  }
}

function card(name, balance, edition, debt = 0) {
  const length = balance.replace(/&(?:amp|lt|gt|quot|#39);/g, ' ').length;
  return `<div class="wallet">
    <div class="card-top">${escape(edition)}</div>
    <div class="balance"><span>Available balance</span><strong class="${length > 9 ? 'long' : length > 6 ? 'medium' : ''}">${balance}</strong></div>
    <div class="card-foot"><span>${name}</span>${debt ? '<span>Owed ' + money(debt) + '</span>' : ''}</div>
  </div>`;
}

function setup() {
  return `<form id="setup">
    ${game ? '' : '<h1>New game</h1>'}
    ${select('edition', 'Board', [['uk','UK Classic · London'], ['us','US Classic · Atlantic City'], ['other','Other edition']])}
    <div id="custom" hidden>
      <div class="pair"><label>Edition name<input name="title" maxlength="30" value="My edition" required></label>
      <label>Currency<input name="symbol" maxlength="4" value="£" required></label></div>
      <div class="pair">${input('start','Starting balance',1500)}${input('salary','GO salary',200,0)}
        ${input('income','Income tax',200,0)}${input('tax','Second tax',100,0)}${input('jail','Leave Jail',50,0)}</div>
    </div>
    <fieldset><legend>Payment rules</legend>
      <div class="modes">
        <label><input type="radio" name="mode" value="strict" checked><b>Strict</b><small>Banker approves every entry.</small></label>
        <label><input type="radio" name="mode" value="house"><b>House rules</b><small>Instant claims. Players can challenge rewards.</small></label>
      </div>
    </fieldset>
    <fieldset><legend>Player names</legend>
      <div id="names"><input name="player" placeholder="Player 1" aria-label="Player 1" maxlength="22" required>
        <input name="player" placeholder="Player 2" aria-label="Player 2" maxlength="22" required></div>
      ${button('add', '+ Add player', 'plain')}
    </fieldset>
    <label class="check"><input type="checkbox" name="playing" checked> I’m playing as Player 1 on this laptop</label>
    <button class="primary wide">Start game</button>
  </form>`;
}

function details(plan) {
  const lines = plan.payments.map(([from, to, amount]) =>
    `<div class="line"><span>${fullName(from)} → ${fullName(to)}</span><b>${money(amount)}</b></div>`).join('');
  return `<b>${escape(plan.title)}</b>${plan.note ? '<p>' + escape(plan.note) + '</p>' : ''}
    ${lines || '<p>No money changes hands.</p>'}`;
}

function render() {
  $('#tools').innerHTML = game && state.banker ? button('invite', 'Invite players', 'outline') +
    button('new', 'New game', 'plain') : '';
  if (!game) {
    const form = state.banker ? setup() : `<form id="join"><h1>Join your game</h1>
      <p>Enter the one-use code for your seat from the banker’s laptop.</p>
      <label>Player code<input inputmode="numeric" name="code" pattern="[0-9]{8}" maxlength="8" required
        autocomplete="one-time-code" placeholder="8 digits"></label>
      <button class="primary wide">Join game</button></form>`;
    main.innerHTML = `<div class="welcome"><section class="intro">${card('Player 1', '£1,500', 'UK Classic')}
      <h2>Money for the table</h2><p>Keep the board and cards in front of you. Use your wallet for payments, rewards and the cash in a trade.</p>
      </section><section class="panel">${form}</section></div>`;
    return;
  }
  const me = mySeat();
  const inPlay = seats().length > 1;
  const canPay = inPlay && (state.banker || !game.players[me].out);
  const balance = me ? money(game.players[me].cash) : money(seats().reduce((sum, [id]) => sum + game.players[id].cash, 0));
  const role = state.banker ? 'Banker' : 'Player';
  const mode = game.mode === 'strict' ? 'Strict' : 'House rules';
  const pending = Object.values(game.pending).filter(item => state.banker || item.actor === me || item.plan.seat === me);
  const challenges = game.log.filter(r => r.challenge && !r.decision && !r.undone);
  const waiting = pending.map(({id, plan, actor}) => `<article>
    <small>Requested by ${fullName(actor)}</small>${details(plan)}
    <div class="buttons">${state.banker ? button('approve', 'Approve', 'primary', id) : ''}
    ${state.banker || actor === me ? button('decline', state.banker ? 'Decline' : 'Withdraw', 'outline', id) : ''}</div></article>`).join('');
  const review = challenges.map(r => `<article><small>Challenged by ${fullName(r.challenge.by)}</small>
    ${details(r)}<p>${escape(r.challenge.reason)}</p>${state.banker ? `<div class="buttons">
    ${button('uphold', 'Keep claim', 'outline', r.id)}${button('reverse', 'Overturn claim', 'danger', r.id)}</div>` : ''}</article>`).join('');
  const activePlayers = seats();
  const roster = Object.entries(game.players).map(([id, p]) => {
    const remove = state.banker && !p.out && activePlayers.length > 1 ?
      button('removePlayer', 'Remove', 'plain remove-player', id) : '';
    const status = p.out ? p.removed ? 'Removed from game' : 'Bankrupt' :
      id === me ? 'You' : id === game.host ? 'Banker' : '';
    return `<div class="person">
      <span class="avatar a${id}">${escape(p.name[0].toUpperCase())}</span>
      <div class="who"><b>${fullName(id)}</b><small>${status}</small>
        ${remove}</div>
      <div class="cash"><b>${money(p.cash)}</b>${totalDebt(id) ? '<small>Owes ' + money(totalDebt(id)) + '</small>' : ''}</div>
      </div>`;
  }).join('');
  const bills = game.debts.map(d => `<article>
    <b>${escape(d.title)}</b><div class="line"><span>${fullName(d.from)} → ${fullName(d.to)}</span><b>${money(d.amount)}</b></div>
    ${state.banker && inPlay ? button('bankrupt', 'Declare bankruptcy', 'plain', d.from) : ''}</article>`).join('');
  const history = game.log.slice().reverse().map(r => {
    const reward = game.mode === 'house' && !r.approved && r.payments[0]?.[0] === '0' && !r.undone;
    const cardClaim = game.mode === 'house' && r.kind === 'card' &&
      r.seat !== state.actor && r.actor !== state.actor;
    const bankReward = reward && r.kind === 'bank' && r.actor !== state.actor;
    const flag = (cardClaim || bankReward) && !r.challenge && !r.decision &&
      !game.players[r.seat].out && (state.banker || !game.players[me].out);
    const status = r.undone ? 'Undone' : r.decision === 'reverse' ? 'Reversed' : r.decision === 'uphold' ? 'Upheld'
      : r.challenge ? 'Challenged' : r.kind === 'reversal' ? 'Reversal'
        : reward ? 'Claimed' : r.approved ? 'Banker approved' : 'Posted';
    return `<article class="entry ${r.undone ? 'undone' : ''}">
      <div class="entry-label"><small>${new Date(r.time).toLocaleTimeString('en-GB', {hour:'2-digit',minute:'2-digit'})}
        · ${fullName(r.actor)}</small><small>${status}</small></div>${details(r)}
      ${r.owed.map(d => `<small>Unpaid at posting · ${fullName(d.from)} · ${money(d.amount)}</small>`).join('')}
      ${r.settled.map(([from,to,amount]) => `<small>Debt paid · ${fullName(from)} → ${fullName(to)} · ${money(amount)}</small>`).join('')}
      ${flag ? button('challenge','Challenge','plain',r.id) : ''}
      ${state.banker && r === game.log.at(-1) && !r.undone ? button('undo','Undo last entry','plain',r.id) : ''}</article>`;
  }).join('');
  main.innerHTML = `<div class="dashboard">
    <section class="wallet-area">
      <div class="section-title"><h1>${state.banker && !me ? 'Table funds' : 'My wallet'}</h1><span class="mode">${role} · ${mode}</span></div>
      ${card(me ? fullName(me) : 'Banker', balance, game.rules.title, totalDebt(me))}
      ${canPay ? `<div class="actions">
        ${button('pay','<i aria-hidden="true">↗</i>Pay')}${button('bill','<i aria-hidden="true">↙</i>Collect')}
        ${button('bank','<i class="mark" aria-hidden="true"><i></i></i>Bank')}${button('cards','<i class="deck-icon" aria-hidden="true">?</i>Cards')}
      </div>` : `<p>${inPlay ? 'Your seat is out of the game.' : fullName(seats()[0][0]) + ' wins the game.'}</p>`}
    </section>
    <section class="panel roster"><div class="section-title"><h2>Players</h2><small>${activePlayers.length} active</small>
      ${state.banker && activePlayers.length < 6 ? button('addPlayer', '+ Add player', 'outline') : ''}</div>
      ${roster}</section>
    <div class="ledger">
      ${waiting || review ? `<section class="panel inbox"><h2>Awaiting review</h2>${waiting}${review}</section>` : ''}
      ${bills ? `<section class="panel debts"><h2>Unpaid bills</h2><p>Incoming money pays these first.</p>${bills}</section>` : ''}
      <section class="panel history"><h2>Activity</h2>${history || '<p>Payments and rewards appear here.</p>'}</section>
    </div></div>`;
}

function payment(kind, values = {}) {
  const me = mySeat();
  const players = seats();
  const rules = game.rules;
  const seat = values.seat || players.find(([id]) => id === me)?.[0] || players[0][0];
  const people = players.filter(([id]) => id !== seat);
  const titles = {pay: 'Pay a player', bill: state.banker ? 'Enforce payment' : 'Request payment',
    bank: 'Bank payment', card: 'Card payment', bankrupt: 'Declare bankruptcy'};
  let body = '';
  if (kind === 'pay' || kind === 'bill') {
    const reasons = ['Rent', 'Trade', 'Other payment'];
    const from = state.banker ? select('seat', 'From', players, seat) :
      kind === 'bill' ? select('seat', 'From', players.filter(([id]) => id !== me), values.seat) :
      `<input type="hidden" name="seat" value="${me}">`;
    const to = kind === 'bill' && !state.banker ? `<input type="hidden" name="other" value="${me}">` :
      select('other', 'To', people, values.other);
    body = from + to + select('reason', 'Reason', reasons.map(r => [r,r]), values.reason) +
      input('amount', 'Amount in ' + escape(rules.symbol), values.amount);
    if (kind === 'bill') body += '<p>Once approved, the bank collects the payment and records any shortfall.</p>';
    else body += '<p>For a trade, agree the deal at the table and send the cash difference here.</p>';
  } else {
    body = state.banker ? select('seat', 'Player', players, seat) : `<input type="hidden" name="seat" value="${me}">`;
    if (kind === 'bank') {
      const fixed = [['GO', rules.salary], ['Income Tax', -rules.income], [rules.taxName, -rules.tax], ['Leave Jail', -rules.jail]];
      const choices = fixed.filter(([, amount]) => amount).map(([name, amount]) =>
        [name, name + ' · ' + (amount > 0 ? '+' : '−') + money(Math.abs(amount))]);
      for (const reason of ['Buy property', 'Auction', 'Buy building', 'Building auction', 'Sell building',
                            'Mortgage', 'Redeem mortgage', 'Mortgage interest']) choices.push([reason, reason]);
      if (!Object.keys(rules.cards).length) choices.push(['custom', 'Other card or bank payment']);
      const reason = values.reason || choices[0][0];
      body += select('reason', 'Reason', choices, reason);
      if (reason === 'custom') {
        body += select('direction','Direction',[['collect','Collect from bank'],['pay','Pay bank']],values.direction);
        body += `<label>Reason on card<input name="description" maxlength="80" required value="${escape(values.description || '')}"></label>`;
      }
      if (!fixed.some(([name]) => name === reason)) {
        const amountLabel = reason.includes('ortgage') ? 'Mortgage value on deed' : reason === 'Sell building' ?
          'Full building price on deed' : reason.includes('auction') || reason === 'Auction' ? 'Winning bid' : 'Amount';
        body += input('amount', amountLabel + ' in ' + escape(rules.symbol), values.amount);
      }
      if (reason === 'GO') body += '<p>Use this once when passing or landing on GO. Card salaries are included under Cards.</p>';
    } else if (kind === 'card') {
      const card = rules.cards[values.key];
      body += `<input type="hidden" name="key" value="${values.key}"><strong>${escape(card.name)}</strong>`;
      if (card.repairs) {
        body += `<div class="pair">${input('houses','Houses',values.houses ?? 0,0,32)}
          ${input('hotels','Hotels',values.hotels ?? 0,0,12)}</div><p>Count each hotel separately from your houses.</p>`;
      }
      if (card.move) {
        const squares = [['7','First · light blue'], ['22','Second · red'], ['36','Third · dark blue']];
        body += select('source','Chance square', squares, values.source);
        if (card.move !== 'back' || values.source === '22') {
          body += select('other','Rent requested by', [['','No rent'], ...people], values.other);
          if (values.other && people.some(([id]) => id === values.other)) {
            if (card.move === 'utility') body += input('dice','Fresh roll · total of two dice',values.dice,2,12);
            else if (card.move === 'station') body += input('stations','Stations owned by this player',values.stations,1,4);
            else body += input('amount','Rent on deed in ' + escape(rules.symbol),values.amount);
          }
        }
      }
      if (card.note) body += '<p>' + escape(card.note) + '</p>';
      if (card.amount || card.each) body += '<p>' + cardEffect(card) + '</p>';
    } else {
      body += '<p>Use this after the player has exhausted their options for raising cash. The bank closes their unpaid bills and removes them from play.</p>';
    }
  }
  dialog(titles[kind], `<form id="payment" data-kind="${kind}">${body}<button class="primary wide">Review</button></form>`);
}

function cardEffect(card) {
  if (card.repairs) return '−' + money(card.repairs[0]) + '/house · −' + money(card.repairs[1]) + '/hotel';
  if (card.move) return {station:'Double rent',utility:'10 × dice',back:'Check landing'}[card.move] || 'Check GO & rent';
  const value = card.amount || card.each;
  return value ? (value > 0 ? '+' : '−') + money(Math.abs(value)) + (card.each ? ' each' : '') : 'No cash';
}

function cards() {
  if (!Object.keys(game.rules.cards).length) {
    payment('bank', {reason:'custom'});
    return;
  }
  const options = Object.entries(game.rules.cards).filter(([, c]) => c.deck === deck);
  dialog('Cards', `<div class="tabs">
    ${button('deck','Community Chest',deck === 'Community Chest' ? 'primary' : '', 'Community Chest')}
    ${button('deck','Chance',deck === 'Chance' ? 'primary' : '', 'Chance')}</div>
    <p>Choose the card you drew at the table.</p>
    <div class="card-list">${options.map(([id, c]) => button('card',
      `<span>${escape(c.name)}${c.copies ? ' · ×2' : ''}</span><small>${cardEffect(c)}</small>`, 'row', id)).join('')}</div>`);
}

function invite() {
  const address = state.address;
  const codes = Object.entries(game.players).filter(([, player]) => !player.out).map(([id]) => `<div class="line">
    <b>${fullName(id)}</b>${state.codes[id] ? '<code>' + state.codes[id] + '</code>' :
      button('pair','Replace code','outline',id)}</div>`).join('');
  dialog('Invite players', `<p>Connect each phone to this laptop through Tailscale. Open the address below in a browser.</p>
    <div class="address">${address || 'Connect Tailscale and restart the bank.'}</div>
    <p>Give each player their own one-use code. Replacing a code disconnects that seat’s previous phone.</p>${codes}`);
}

function addPlayer() {
  dialog('Add player', `<p>They start with ${money(game.rules.start)}. Their one-use code will appear under Invite players.</p>
    <form id="addPlayer"><label>Player name<input name="name" maxlength="22" required></label>
      <button class="primary wide">Add player</button></form>`);
}

document.addEventListener('click', event => {
  const target = event.target.closest('button');
  if (!target || busy) return;
  const {do: action, id} = target.dataset;
  if (target.id === 'close') popup.close();
  if (action === 'add') {
    const count = $('#names').children.length + 1;
    $('#names').insertAdjacentHTML('beforeend', `<input name="player" placeholder="Player ${count}"
      aria-label="Player ${count}" maxlength="22" required>`);
    if (count === 6) target.hidden = true;
    $('#names').lastElementChild.focus();
  } else if (action === 'new') {
    dialog('Start another game?', '<p>The current ledger will be archived and players will need new codes.</p>' +
      button('setup','Set up new game','primary wide'));
  } else if (action === 'setup') dialog('New game', setup());
  else if (action === 'invite') invite();
  else if (action === 'addPlayer') addPlayer();
  else if (action === 'removePlayer') {
    const player = game.players[id];
    dialog(`Remove ${player.name}?`, `<p>They will be marked out, their phone session and unused code disabled, and their debts handled like bankruptcy. Past activity stays in the ledger; resolve physical assets at the table.</p>
      ${button('confirmRemove','Remove player','danger wide',id)}`);
  } else if (action === 'confirmRemove') request({op:'remove_player', seat:id});
  else if (action === 'cards' || action === 'deck') {
    if (action === 'deck') deck = id;
    cards();
  } else if (action === 'card') payment('card', {key:id});
  else if (action === 'bankrupt') payment(action, {seat:id});
  else if (['pay','bill','bank'].includes(action)) payment(action);
  else if (action === 'edit') payment(preview.action.kind, preview.action);
  else if (action === 'submit') request(preview);
  else if (action === 'pair') request({op:action, seat:id});
  else if (action === 'challenge') {
    const receipt = game.log.find(r => r.id === id);
    dialog(receipt.kind === 'card' ? 'Challenge card claim' : 'Challenge reward',
      `<form id="challenge" data-id="${id}"><p>The banker will check the physical card and decide whether to keep or overturn the claim.</p>
        <label>What happened?<input name="reason" maxlength="80" required></label>
        <button class="primary wide">Send to banker</button></form>`);
  } else if (action === 'undo' || action === 'reverse') {
    const receipt = game.log.find(r => r.id === id);
    dialog(action === 'undo' ? 'Undo last entry?' : 'Overturn claim?', `<div class="summary">${details(receipt)}</div>
      <p>${action === 'undo' ? 'Restore the balances and bills from before this entry.' :
        'Reverse the amounts already paid and cancel any unpaid debt created by this claim. If money has been spent, affected players may owe the reversal.'}</p>
      ${button('confirm', action === 'undo' ? 'Undo entry' : 'Overturn claim', 'danger wide', id)}`);
    $('#content [data-do="confirm"]').dataset.op = action;
  } else if (action === 'confirm') request({op:target.dataset.op, id});
  else if (['approve','decline','uphold'].includes(action)) request({op:action, id});
});

document.addEventListener('change', event => {
  const field = event.target;
  if (field.name === 'edition') {
    $('#custom').hidden = field.value !== 'other';
    for (const node of $('#custom').querySelectorAll('input')) node.disabled = $('#custom').hidden;
  }
  if (field.form?.id === 'payment' && ['seat','other','reason','source'].includes(field.name)) {
    const values = Object.fromEntries(new FormData(field.form));
    if (field.name === 'reason' || field.name === 'other') delete values.amount;
    payment(field.form.dataset.kind, values);
    $('#payment [name="' + field.name + '"]')?.focus();
  }
});

document.addEventListener('submit', event => {
  event.preventDefault();
  const form = event.target;
  const fields = new FormData(form);
  const data = Object.fromEntries(fields);
  for (const node of form.querySelectorAll('input[type=number]')) data[node.name] = node.valueAsNumber;
  if (form.id === 'setup') {
    request({...data, op:'new', names:fields.getAll('player'), host:data.playing ? '1' : ''});
  } else if (form.id === 'addPlayer') request({op:'add_player', name:data.name});
  else if (form.id === 'join') request({op:'join', code:data.code});
  else if (form.id === 'challenge') request({op:'challenge', id:form.dataset.id, reason:data.reason});
  else {
    if (data.source) data.source = Number(data.source);
    request({op:'preview', action:{kind:form.dataset.kind, ...data}});
  }
});

async function refresh() {
  polling = request();
  await polling;
  polling = null;
  setTimeout(refresh, 1500);
}
refresh();
