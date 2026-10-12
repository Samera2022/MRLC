const { chromium } = require(process.env.MRLC_PLAYWRIGHT || '../../Router/claude-code-router/node_modules/@playwright/test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

(async () => {
  const browser = await chromium.launch({headless: true});
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const base = process.env.MRLC_UI_TEST_URL;
  const evidence = process.env.MRLC_UI_EVIDENCE || '/tmp/mrlc-ui-evidence';
  fs.mkdirSync(evidence, {recursive: true});
  await page.goto(base);
  // Grouped nav items live in collapsed groups; expand the group that owns an item before
  // clicking it so the test exercises the real navigation exactly as a user would.
  const navKeys = {'项目角色':'roles','Frontier':'frontier','Review':'delegations',
    '证据链':'evidence','A2CM':'candidates','运维':'operations','项目':'projects',
    '会话':'sessions','调度':'scheduler','交付物':'artifacts','Memory':'memory',
    '预算与用量':'usage','审计':'audit','Debug Trace':'events','管理':'admin'};
  const navTo = async (name) => {
    const key = navKeys[name] || name;
    const header = page.locator(`#navigation .nav-group-header[data-owns~="${key}"]`);
    if (await header.count()) {
      if ((await header.getAttribute('aria-expanded')) !== 'true') await header.click();
    }
    await page.locator('#navigation').getByRole('button', {name, exact: true}).click();
  };
  await page.locator('#token').fill(process.env.MRLC_UI_TEST_TOKEN);
  await page.getByRole('button', {name: '登录', exact: false}).click();
  await page.locator('#workspace').waitFor({state:'visible'});
  await page.getByRole('button', {name: '新建项目', exact: true}).click();
  await page.locator('#editor-input').fill('浏览器验收 / Atlas');
  await page.locator('#submit-editor').click();
  await page.waitForFunction(() => document.querySelector('#breadcrumb').textContent === '浏览器验收 / Atlas');
  await page.locator('.conversation-layout').waitFor();
  const resources = page.locator('.conversation-resources details');
  await resources.locator('summary').waitFor();
  assert.match(await resources.textContent(), /Strata 后端/);
  // Accessibility contract that automation can actually check: live regions announce
  // connection state, the skip link is reachable, and interactive icon buttons are named.
  assert.equal(await page.locator('#connection').getAttribute('role'), 'status');
  assert.equal(await page.locator('#connection').getAttribute('aria-live'), 'polite');
  assert.equal(await page.locator('#sync-time').getAttribute('aria-live'), 'polite');
  assert.equal(await page.locator('a.skip').getAttribute('href'), '#main');
  const unnamed = await page.evaluate(() => [...document.querySelectorAll('button')].filter(b => {
    const label = (b.getAttribute('aria-label') || '').trim();
    const text = (b.textContent || '').trim();
    return !label && !text;
  }).map(b => b.id || b.className));
  assert.deepEqual(unnamed, [], 'icon buttons must expose an accessible name');
  await page.keyboard.press('Control+k');
  await page.locator('#palette').waitFor({state:'visible'});
  await page.locator('#palette-results').getByRole('button', {name:'总览',exact:true}).click();
  await page.waitForFunction(() => document.querySelector('#page-title').textContent === '总览');
  assert.equal(await page.locator('#page-title').textContent(), '总览');
  assert.match(await page.locator('#content').textContent(), /需要你处理/);
  assert.match(await page.locator('#content').textContent(), /Strata 后端/);
  await navTo('项目角色');
  await page.waitForFunction(() => document.querySelector('#page-title').textContent === '项目角色');
  // Expanding a group rebuilds the rail. lucide must re-run so the rebuilt <i data-lucide>
  // placeholders become SVG; otherwise every icon in the rail disappears after a toggle.
  const railIcons = await page.evaluate(() => ({
    svg: document.querySelectorAll('#navigation svg.lucide').length,
    raw: document.querySelectorAll('#navigation i[data-lucide]').length,
  }));
  assert.ok(railIcons.svg > 0, 'navigation icons must survive a group toggle');
  assert.equal(railIcons.raw, 0, 'no un-rendered lucide placeholders may remain');
  assert.match(await page.locator('#content').textContent(), /dev\.pm/);
  assert.match(await page.locator('#content').textContent(), /继承 Profile/);
  await page.getByRole('button', {name: '新增自定义角色', exact: true}).click();
  await page.locator('#role-field-role_id').fill('dev.qa');
  await page.locator('#role-field-module').fill('质量验证');
  await page.locator('#role-field-responsibility').fill('设计验收用例与 regression 覆盖度');
  await page.locator('#role-field-keywords').fill('regression, 覆盖度');
  await page.locator('#role-field-rationale').fill('浏览器验收新增角色');
  await page.locator('.role-editor button[type=submit]').click();
  await page.waitForFunction(() => document.querySelector('#content').textContent.includes('dev.qa'));
  assert.match(await page.locator('#content').textContent(), /项目自定义/);
  await page.getByRole('button', {name: '编辑', exact: true}).first().click();
  await page.locator('#role-field-rationale').fill('浏览器验收覆盖角色职责');
  await page.locator('.role-editor button[type=submit]').click();
  await page.waitForFunction(() => !document.querySelector('.role-editor'));
  await page.getByRole('button', {name: '授权配置角色', exact: true}).first().click();
  await page.waitForFunction(() => document.querySelector('#content').textContent.includes('role.configure'));
  assert.match(await page.locator('#content').textContent(), /授权/);
  await page.getByRole('button', {name: '任务', exact: true}).click();
  await page.getByRole('button', {name: '新建任务', exact: true}).click();
  await page.locator('#editor-input').fill('验证三端状态与真实持久化');
  await page.locator('#submit-editor').click();
  await page.locator('.table-wrap').getByRole('button', {name: '验证三端状态与真实持久化'}).waitFor();
  await page.locator('#debug-toggle').click();
  assert.equal(await page.locator('#debug-toggle').getAttribute('aria-pressed'), 'true');
  await page.locator('.table-wrap').getByRole('button', {name: '验证三端状态与真实持久化'}).click();
  await page.locator('#inspector').waitFor({state:'visible'});
  assert.match(await page.locator('#detail').textContent(), /CREATED/);
  assert.match(await page.locator('#detail').textContent(), /task_id/);
  await page.locator('#close-detail').click();
  await page.locator('#debug-toggle').click();
  await navTo('Frontier');
  await page.getByRole('button', {name:'发起 CONSULT 咨询',exact:true}).click();
  await page.locator('#editor-input').fill('证据充分性判断');
  await page.locator('#field-parent_task_id').waitFor();
  await page.locator('#field-owner_session_id').fill('ses-console');
  await page.locator('#field-budget').fill('300');
  await page.locator('#submit-editor').click();
  await page.locator('.table-wrap').getByRole('button', {name:/^inv_/}).waitFor();
  await page.locator('.table-wrap').getByRole('button', {name:/^inv_/}).click();
  await page.locator('#inspector').waitFor({state:'visible'});
  assert.match(await page.locator('#detail').textContent(), /console advisor advice for 证据充分性判断/);
  await page.locator('#close-detail').click();
  await page.getByRole('button', {name:'发起 DELEGATE 委派',exact:true}).click();
  await page.waitForFunction(() => document.querySelector('#editor-context').textContent.startsWith('R3 · one managed Child'));
  await page.locator('#field-capability').fill('implementation');
  await page.locator('#field-objective').fill('Create hello.py');
  await page.locator('#field-acceptance_commands').fill(`python3 -c 'import hello; assert hello.greet("A") == "Hello, A"'`);
  await page.locator('#field-owner_session_id').fill('ses-console');
  await page.locator('#field-budget').fill('300');
  const parentTask = (await page.locator('#editor-context').textContent()).split('父任务：')[1];
  await page.locator('#field-confirmation').fill(parentTask);
  await page.locator('#editor-input').fill('委派实现并独立验收');
  await page.locator('#submit-editor').click();
  await page.locator('.table-wrap').getByText('CHILD_', {exact:false}).first().waitFor();
  await navTo('Review');
  await page.locator('.table-wrap').getByText('待审查 · WAIT_OWNER_REVIEW').waitFor({timeout: 30000});
  await page.locator('.table-wrap').getByRole('button', {name:/^evt_/}).click();
  await page.locator('#inspector').waitFor({state:'visible'});
  await page.getByRole('button', {name:'审查结果',exact:true}).click();
  await page.locator('#field-decision').selectOption('ACCEPT');
  await page.locator('#editor-input').fill('diff 与独立验收已核对');
  await page.locator('#submit-editor').click();
  await page.locator('.table-wrap').getByText('已接受 · ACCEPTED').waitFor();
  await navTo('证据链');
  await page.locator('.evidence-chain').getByText('链路完整 · COMPLETE').waitFor({timeout: 10000});
  assert.equal(await page.locator('.evidence-steps li').count(), 8);
  assert.equal(await page.locator('.evidence-steps').getByText('已记录 · PRESENT').count(), 8);
  assert.match(await page.locator('.evidence-chain').textContent(), /Parent re-ran .* → PASS/);
  for (const width of [390, 1440]) {
    await page.setViewportSize({width, height: width < 768 ? 844 : 1000});
    await page.screenshot({path: path.join(evidence, `evidence-${width}.png`), fullPage: true});
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth), false,
      `evidence overflow at ${width}`);
  }
  await page.setViewportSize({width:1440,height:1000});
  await navTo('A2CM');
  await page.locator('.table-wrap').getByRole('button', {name:'cand_obs-browser'}).click();
  await page.locator('#inspector').waitFor({state:'visible'});
  assert.doesNotMatch(await page.locator('#detail').textContent(), /private browser statement/);
  await page.getByRole('button', {name:'Primary 审查',exact:true}).click();
  await page.locator('#field-decision').selectOption('PROMOTE');
  await page.locator('#field-policy_version').fill('a2cm.policy.v1');
  await page.locator('#field-uncertainty').fill('single source');
  await page.locator('#editor-input').fill('证据与近期会话一致');
  await page.locator('#submit-editor').click();
  await page.locator('.table-wrap').getByText('已提升 · PROMOTED').waitFor();
  await page.locator('#navigation').getByRole('button', {name: '任务', exact: true}).click();
  await page.locator('#debug-toggle').click();
  const screenshots = [];
  for (const width of [360, 375, 390, 768, 1024, 1440, 1920]) {
    await page.setViewportSize({width, height: width < 768 ? 844 : 1000});
    await page.screenshot({path: path.join(evidence, `tasks-${width}.png`), fullPage: true});
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    assert.equal(overflow, false, `overflow at ${width}`);
    const textOverflow = await page.evaluate(() => [...document.querySelectorAll('button,h1,dd')].filter(e => {
      const r = e.getBoundingClientRect();
      return r.width && r.height && e.scrollWidth > e.clientWidth + 2;
    }).map(e => e.textContent));
    assert.deepEqual(textOverflow, [], `text overflow at ${width}`);
    screenshots.push(`tasks-${width}.png`);
  }
  await page.setViewportSize({width:390,height:844});
  await page.locator('.mobile-list').getByRole('button', {name:'验证三端状态与真实持久化'}).click();
  await page.locator('#close-detail').click();
  await context.setOffline(true);
  await page.waitForFunction(() => document.querySelector('#connection').textContent.includes('离线'));
  assert.equal(await page.locator('#create').isDisabled(), true);
  await context.setOffline(false);
  await page.waitForFunction(() => document.querySelector('#connection').textContent === '已同步');
  await page.locator('#menu').click();
  await navTo('项目');
  await page.getByRole('button', {name:'新建项目',exact:true}).click();
  await page.locator('#editor-input').fill('手机端新建');
  await page.locator('#submit-editor').click();
  await page.waitForFunction(() => document.querySelector('#breadcrumb').textContent === '手机端新建');
  const mobileResources = page.locator('.conversation-resources details');
  assert.equal(await mobileResources.evaluate(node => node.open), false);
  await mobileResources.locator('summary').click();
  await mobileResources.getByText(/Strata 原生槽位/).waitFor({state:'visible'});
  await page.locator('#menu').click();
  await navTo('运维');
  await page.getByRole('button', {name:'备份 Infra',exact:true}).click();
  await page.locator('#editor-input').fill('手机端本地恢复验收');
  await page.locator('#field-confirmation').fill('wrong target');
  await page.locator('#submit-editor').click();
  assert.match(await page.locator('#editor-error').textContent(), /不一致/);
  await page.locator('#field-confirmation').fill('infra');
  await page.locator('#submit-editor').click();
  await page.waitForFunction(() => document.querySelector('#content').textContent.includes('SUCCEEDED'));
  const backup = await page.locator('.mobile-list .record-title').first().textContent();
  await page.locator('.mobile-list .record-title').first().click();
  await page.getByRole('button', {name:'恢复演练',exact:true}).click();
  await page.locator('#editor-input').fill('只恢复到新实例');
  await page.locator('#field-confirmation').fill(backup);
  await page.locator('#submit-editor').click();
  await page.waitForFunction(() => [...document.querySelectorAll('.mobile-list .status')].filter(e => e.textContent === 'SUCCEEDED').length === 2);
  await page.locator('#close-detail').click();
  await page.getByRole('button', {name:'导出审计',exact:true}).click();
  await page.locator('#editor-input').fill('下载本项目审计');
  const downloadPromise = page.waitForEvent('download');
  await page.locator('#submit-editor').click();
  const download = await downloadPromise;
  const exported = JSON.parse(fs.readFileSync(await download.path(), 'utf8'));
  assert.ok(exported.records.some(e => e.action === 'create_backup' && e.risk === 3));
  assert.equal(await page.locator('#token').inputValue(), '');
  // No credentials or tokens may be persisted; the only allowed keys are the navigation UI
  // preferences (open group, pinned set, expand flags), never secret material.
  const stored = await page.evaluate(() => Object.fromEntries(Object.entries(localStorage)));
  const NAV_KEYS = ['mrlc.nav.groups', 'mrlc.nav.open', 'mrlc.nav.state'];
  assert.deepEqual(Object.keys(stored).filter(k => !NAV_KEYS.includes(k)), []);
  const navGroups = JSON.parse(stored['mrlc.nav.groups'] || '{}');
  assert.ok(Object.values(navGroups).every(flag => typeof flag === 'boolean'));
  const navState = JSON.parse(stored['mrlc.nav.state'] || '{"pinned":[]}');
  assert.ok(Array.isArray(navState.pinned));
  assert.deepEqual(errors, []);
  fs.writeFileSync(path.join(evidence, 'browser-report.json'), JSON.stringify({
    status:'PASS', environments:['desktop Chromium','mobile emulation'], screenshots,
    checks:['login','create-project','project-roles','role-grant','create-task','structured-details','debug-mode','command-palette','overview-actions',
      'desktop-resources','mobile-resource-disclosure','responsive-overflow','offline-resync',
      'reject-wrong-target','authorized-backup','new-instance-restore','audit-download','no-local-storage-credentials','accessible-names-and-live-regions','nav-icons-survive-toggle','no-page-errors'],
    not_verified:['physical mobile device','screen reader'],
  }, null, 2) + '\n');
  console.log('Browser acceptance passed');
  await browser.close();
})().catch(error => {console.error(error); process.exit(1);});
