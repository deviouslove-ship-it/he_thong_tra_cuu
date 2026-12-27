// Real Chrome, existing test accounts and two unapproved scan drafts. No route mocks.
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const wait = ms => new Promise(resolve => setTimeout(resolve, ms))
const button = (page, name) => page.getByRole('button', { name, exact: true })
const extract = 'Trích xuất lại PDF gốc'
const fixtureFile = process.env.SCAN_TEST_CASES || path.resolve(__dirname, '..', 'fixtures', 'scan_ocr.json')
const fixture = process.argv[2] === '--report' ? null : JSON.parse(fs.readFileSync(fixtureFile, 'utf8')).browser
const cases = fixture?.questions.filter(item => process.env.UI_INCLUDE_TABLE === '1' || !item.scan) || []

// Capture the actual trusted click, then wait for the matching painted result.
// The second animation frame allows the browser to paint the first one.
function observe({ kind, text, article, quote, doc, displayedTerm }) {
  const visible = element => {
    if (!element) return false
    const r = element.getBoundingClientRect()
    return r.width > 0 && r.height > 0 && r.top < innerHeight && r.bottom > 0
  }
  const matches = () => {
    const area = document.querySelector(kind === 'search'
      ? '[aria-label="Kết quả tìm kiếm"]' : '[aria-label="Kết quả và căn cứ"]')
    const header = area?.querySelector('.doc-card h3')
    if (!visible(header) || !header.textContent.includes(doc)) return false
    if (kind === 'search') {
      return area.querySelector('.search-summary-box').textContent.includes('«' + displayedTerm + '»')
    }
    const answer = document.querySelector('[aria-label="Câu trả lời"]')
    const question = answer?.parentElement.querySelector('.chat-turn-question')
    return question?.textContent === text && visible(answer) &&
      answer.textContent.includes(article) && answer.textContent.replace(/\s+/g, ' ').includes(quote) &&
      answer.querySelector('button[aria-label^="Căn cứ "]') !== null
  }
  window.scanResult = undefined
  if (matches()) throw Error('Previous result still matches')
  performance.clearResourceTimings()
  document.addEventListener('click', function start(event) {
    if (!event.isTrusted) return
    const started = event.timeStamp
    const frame = () => {
      if (matches()) {
        requestAnimationFrame(() => {
          if (!matches()) return frame()
          const answer = document.querySelector('[aria-label="Câu trả lời"]')
          window.scanResult = {
            start: performance.timeOrigin + started,
            ms: Number((performance.now() - started).toFixed(2)),
            outcome: answer?.dataset.outcome,
            overview: !!answer?.querySelector('.ai-interpretation'),
          }
          // Diagnostic only, after capturing the UI time. Never log URLs or session IDs.
          const api = performance.getEntriesByType('resource').find(entry =>
            entry.startTime >= started && entry.initiatorType === 'fetch' &&
            new URL(entry.name).pathname.endsWith(kind === 'search' ? '/search/comprehensive' : '/turns'))
          if (api) window.scanResult.fetchMs = Number(api.duration.toFixed(2))
        })
      } else if (performance.now() - started < 30000) requestAnimationFrame(frame)
    }
    requestAnimationFrame(frame)
  }, { capture: true, once: true })
}

async function measure(page, kind, index) {
  const { search: term, question, section: article, quote, document: doc,
    displayedTerm = term } = cases[index % cases.length]
  const search = kind === 'search'
  const text = search ? term : question
  if (!search && await button(page, 'Câu hỏi mới').isVisible()) {
    await button(page, 'Câu hỏi mới').click()
  }
  const field = search ? page.getByRole('searchbox', { name: 'Nội dung cần tìm' })
    : page.getByRole('textbox', { name: 'Câu hỏi tra cứu' })
  await field.fill(text)
  await page.evaluate(observe, { kind, text, article, quote, doc, displayedTerm })
  await button(page, search ? 'Tìm kiếm' : 'Tra cứu').click()
  await page.waitForFunction(() => window.scanResult, null, { timeout: 31000 })
  return { index, kind, doc, ...await page.evaluate(() => window.scanResult) }
}

async function block(pages, mode, offset, count, record, screenshot) {
  const { curator, search, qa } = pages
  const reextract = button(curator, extract)
  let index = offset
  let shots = Boolean(screenshot)
  assert(await qa.getByRole('checkbox', { name: 'Tự động tổng quan AI' }).isChecked())
  assert(await search.getByRole('radio', { name: 'Tìm theo nghĩa (toàn diện)' }).isChecked())
  while (index < offset + count) {
    // Only observe requests. Time the reader inside Chrome, never at the HTTP layer.
    const response = curator.waitForResponse(r => r.url().endsWith('/reextract'), { timeout: 140000 })
    const request = curator.waitForRequest(r => r.url().endsWith('/reextract'))
    await reextract.click()
    await request
    const from = Date.now()
    let until
    const finished = response.then(r => { until = Date.now(); return r.status() })
    await wait(950)
    const samples = []
    while (!until && index < offset + count) {
      const started = Date.now()
      const id = index
      const result = await measure(search, 'search', id)
      await wait(740)
      if (until) {
        samples.push(result)
        break
      }
      const answer = await measure(qa, 'qa', id)
      assert.equal(answer.outcome, 'direct')
      assert(!answer.overview, 'Unexpected separate AI overview for explicit citation')
      samples.push(result, answer)
      if (!until || answer.start + answer.ms <= until) index++
      if (shots && !until && (cases[id % cases.length].scan || !cases.some(item => item.scan))) {
        await screenshot(search, mode + '-search')
        await screenshot(qa, mode + '-qa')
        shots = false
      }
      await wait(Math.max(0, 2250 - (Date.now() - started)))
    }
    const status = await finished
    record({ mode, from, until, status, samples })
    assert.equal(status, 200, 'Scan failed')
    // The renderer and the response event can finish in the same millisecond.
    // Reconcile the last pair after we know the actual response timestamp.
    const last = samples.at(-1)
    if (last?.kind === 'qa' && last.index === index - 1 && last.start + last.ms > until) {
      index--
    }
    await curator.locator('button:enabled').filter({ hasText: extract }).waitFor({timeout: 10000})
    assert(!await curator.getByRole('alert').count(), 'Check the draft review panel')
    const content = await curator.locator('details').first().textContent()
    assert.equal(content.includes(fixture.scanMarker), mode === 'tables', 'Unexpected scan text')
    // A scan may finish between the two clicks. Retry the same case on a
    // clean page so neither mode skips different questions at scan boundaries.
    if (samples.at(-1)?.index === index) {
      await search.goto(new URL(search.url()).origin)
      await button(search, 'Tìm kiếm văn bản').click()
      await search.getByRole('searchbox', { name: 'Nội dung cần tìm' }).waitFor()
    }
    await wait(500)
  }
  return index
}

async function openPages(browser, url, title, passwords) {
  assert(['127.0.0.1', 'localhost'].includes(new URL(url).hostname), 'Only use disposable local instances')
  async function open(user, section) {
    const page = await browser.newPage({
      ignoreHTTPSErrors: true, viewport: { width: 1480, height: 940 }, locale: 'vi-VN',
    })
    await page.goto(url)
    await button(page, 'Đăng nhập').click()
    const dialog = page.getByRole('dialog')
    await dialog.getByLabel('Tên đăng nhập').fill(user)
    await dialog.getByLabel('Mật khẩu', { exact: true }).fill(passwords[user])
    await button(dialog, 'Đăng nhập').click()
    await button(page, section).click()
    return page
  }
  const curator = await open('curator', 'Tài liệu & Duyệt nguồn')
  const draft = curator.getByRole('article').filter({ hasText: title })
  await button(draft, 'Mở PDF & rà soát').click()
  await button(curator, extract).waitFor()
  await curator.locator('summary').first().click()
  const search = await open('chuyenvien', 'Tìm kiếm văn bản')
  const qa = await open('chuyenvien', 'Hỏi đáp')
  return { curator, search, qa }
}

async function run(browser, inputs, passwords, output) {
  assert(cases.length && fixture.scanMarker, 'Missing test cases or expected scan marker')
  fs.mkdirSync(output, {recursive: true})
  const file = path.join(output, 'samples.jsonl')
  fs.writeFileSync(file, '', {flag: 'wx'})
  const shot = (page, name) => page.screenshot({path: path.join(output, name + '.png')})
  const pages = {}
  const next = {legacy: 0, tables: 0}
  const order = process.env.UI_REVERSE_ORDER === '1' ? ['tables', 'legacy'] : ['legacy', 'tables']
  for (const key of order) {
    const {url, title} = inputs[key]
    const p = pages[key] = await openPages(browser, url, title, passwords)
    await shot(p.curator, key + '-draft')
    for (let i = 0; i < cases.length; i++) {
      await measure(p.search, 'search', i)
      await wait(740)
      await measure(p.qa, 'qa', i)
      await wait(1200)
    }
  }
  // Reverse the order every round. Do not tune the sequence using intermediate timings.
  for (let round = 0; round < 4; round++) {
    for (const key of round % 2 ? [...order].reverse() : order) {
      next[key] = await block(pages[key], key, next[key], 25,
        data => fs.appendFileSync(file, JSON.stringify({round, ...data}) + '\n'),
        round ? null : shot)
    }
  }
  return pages
}

// Observe the first cited reply separately from the completed model output.
// Store timing, status and counts only. The question and expected source live in the fixture.
function observeOverview({question, document: expected}) {
  window.overviewSample = {}
  document.addEventListener('click', event => {
    if (!event.isTrusted) return
    const row = window.overviewSample
    row.start = performance.timeOrigin + event.timeStamp
    const visible = el => {
      const rect = el?.getBoundingClientRect()
      return rect && rect.width > 0 && rect.height > 0 && rect.top < innerHeight && rect.bottom > 0
    }
    function sample() {
      const answer = document.querySelector('[aria-label="Câu trả lời"]')
      const source = document.querySelector('[aria-label="Kết quả và căn cứ"] .doc-card h3')
      if (visible(answer) &&
          answer.parentElement.querySelector('.chat-turn-question')?.textContent === question) {
        const ai = answer.querySelector('[aria-label="Diễn giải bằng AI"]')
        const lead = ai?.querySelector('.ai-answer-lead')
        const citation = answer.querySelector('[aria-label^="Căn cứ "]')
        if (!row.early && visible(source) && citation) {
          requestAnimationFrame(() => { row.early = performance.now() - event.timeStamp })
        }
        // The trigger button also appears on the first render, before auto-run
        // starts. Only accept a painted lead or a settled non-model response.
        if (visible(lead) || answer.querySelector('.ai-interpretation [role=alert]') ||
            !answer.querySelector('.ai-interpretation')) {
          requestAnimationFrame(() => {
            row.status = ai?.dataset.status || (answer.querySelector('[role=alert]') ? 'error'
              : citation ? 'no_overview' : 'no_evidence')
            row.source = lead?.dataset.source
            row.matched = Boolean(visible(source) && source.textContent.includes(expected))
            row.citations = ai?.querySelectorAll('.ai-cite-pill').length || 0
            row.verification = ai?.querySelector('.ai-verify-badge')?.innerText
            row.elapsed = performance.now() - event.timeStamp
          })
          return
        }
      }
      if (performance.now() - event.timeStamp < 250000) requestAnimationFrame(sample)
    }
    requestAnimationFrame(sample)
  }, { capture: true, once: true })
}

async function runOverviews(pages, output) {
  assert(fixture.overviews?.length, 'Missing open questions')
  fs.mkdirSync(output, {recursive: true})
  const file = path.join(output, 'overviews.jsonl')
  fs.writeFileSync(file, '', {flag: 'wx'})
  for (const [index, item] of fixture.overviews.entries()) {
    for (const mode of index % 2 ? ['tables', 'legacy'] : ['legacy', 'tables']) {
      const {qa, curator} = pages[mode]
      assert(await qa.getByRole('checkbox', {name: 'Tự động tổng quan AI'}).isChecked())
      const previous = button(qa, 'Câu hỏi mới')
      if (await previous.isVisible()) await previous.click()
      await qa.getByRole('textbox', {name: 'Câu hỏi tra cứu'}).fill(item.question)
      const request = curator.waitForRequest(r => r.url().endsWith('/reextract'))
      const response = curator.waitForResponse(r => r.url().endsWith('/reextract'), {timeout: 145000})
        .then(r => ({until: Date.now(), code: r.status()}), () => ({until: Date.now(), code: 0}))
      await button(curator, extract).click()
      await request
      const from = Date.now()
      await wait(1050)
      await qa.evaluate(observeOverview, item)
      await button(qa, 'Tra cứu').click()
      await qa.waitForFunction(() => window.overviewSample.elapsed, null, {timeout: 250000})
        .catch(error => { if (error.name !== 'TimeoutError') throw error })
      const sample = await qa.evaluate(() => window.overviewSample)
      await qa.screenshot({path: path.join(output, mode + '-overview-' + index + '.png')})
      const {until, code} = await response
      await button(curator, extract).and(curator.locator(':enabled')).waitFor()
      const content = await curator.locator('details').first().textContent()
      const ok = code === 200 && content.includes(fixture.scanMarker) === (mode === 'tables') &&
        sample.start >= from && sample.start < until && sample.matched && sample.early > 0 &&
        sample.citations > 0 && sample.source === 'ai' && ['answered', 'partial'].includes(sample.status)
      const row = {index, mode, from, until, code, ...sample, ok: Boolean(ok)}
      fs.appendFileSync(file, JSON.stringify(row) + '\n')
      console.log(row)
      if (!ok) process.exitCode = 1
    }
  }
}

function percentile(times, p) {
  const sorted = [...times].sort((a, b) => a - b)
  return sorted[Math.ceil(sorted.length * p) - 1]
}

function report(file) {
  const rows = fs.readFileSync(file, 'utf8').trim().split('\n').map(s => JSON.parse(s))
  const stats = {}
  const paired = {}
  const strict = process.argv.includes('--strict')
  for (const mode of ['legacy', 'tables']) {
    const blocks = rows.filter(r => r.mode === mode)
    const values = {search: [], qa: []}
    const counts = [0, 0, 0, 0]
    const byRound = counts.map(() => ({search: [], qa: []}))
    paired[mode] = []
    let excluded = 0
    for (const {round, from, until, status, samples} of blocks) {
      assert.equal(status, 200)
      for (let i = 0; i < samples.length; i += 2) {
        const [search, qa] = samples.slice(i, i + 2)
        if (!qa || search.start < from || qa.start + qa.ms > until) {
          excluded++
          continue
        }
        assert.equal(search.kind, 'search')
        assert.equal(qa.kind, 'qa')
        assert.equal(search.index, qa.index)
        assert.equal(qa.outcome, 'direct')
        assert(!qa.overview)
        assert(search.start + search.ms <= qa.start)
        paired[mode].push([round, search.index, search.doc])
        values.search.push(search.ms)
        values.qa.push(qa.ms)
        byRound[round].search.push(search.ms)
        byRound[round].qa.push(qa.ms)
        counts[round]++
      }
    }
    console.log(mode, {jobs: blocks.length, counts, excluded})
    assert(counts.every(n => n >= 25), 'Need four rounds of at least 25 complete pairs')
    stats[mode] = {}
    for (const [kind, times] of Object.entries(values)) {
      const p95 = percentile(times, 0.95)
      stats[mode][kind] = [p95, ...byRound.map(row => percentile(row[kind], 0.95))]
      console.log(kind, {n: times.length, median: percentile(times, 0.5), p95, max: Math.max(...times)})
    }
  }
  if (strict) {
    // A retry after the scan boundary can be collected separately. Match by
    // round, case and document, without changing any observed durations.
    for (const values of Object.values(paired)) {
      values.sort((a, b) => a[0] - b[0] || a[1] - b[1])
      assert(values.every((pair, i) => pair[1] === i), 'Missing or duplicate case index')
    }
    assert.deepEqual(paired.tables, paired.legacy, 'Unmatched questions between modes')
  }
  for (const kind of ['search', 'qa']) {
    stats.legacy[kind].forEach((baseline, round) => {
      const tables = stats.tables[kind][round]
      const ratio = tables / baseline
      console.log(kind, round || 'overall', baseline, tables, ((ratio - 1) * 100).toFixed(2) + '%')
      if ((!round || strict) && ratio > 1.05) process.exitCode = 1
    })
  }
}

async function main() {
  if (process.argv[2] === '--report') return report(process.argv[3])
  const env = process.env
  const inputs = {
    legacy: {url: env.UI_LEGACY_URL, title: env.UI_LEGACY_DRAFT},
    tables: {url: env.UI_TABLES_URL, title: env.UI_TABLES_DRAFT},
  }
  const passwords = {curator: env.UI_CURATOR_PASSWORD, chuyenvien: env.UI_READER_PASSWORD}
  for (const {url, title} of Object.values(inputs)) assert(url && title)
  assert(passwords.curator && passwords.chuyenvien && env.UI_OUTPUT)
  const browser = await require('playwright').chromium.launch({
    executablePath: env.CHROME_PATH,
    headless: true,
    args: ['--disable-background-timer-throttling', '--disable-backgrounding-occluded-windows',
      '--disable-renderer-backgrounding'],
  })
  try {
    if (process.argv[2] === '--overview') {
      const pages = {}
      for (const [mode, {url, title}] of Object.entries(inputs)) {
        pages[mode] = await openPages(browser, url, title, passwords)
      }
      await runOverviews(pages, env.UI_OUTPUT)
      return
    }
    await run(browser, inputs, passwords, env.UI_OUTPUT)
    report(path.join(env.UI_OUTPUT, 'samples.jsonl'))
  } finally {
    await browser.close()
  }
}

main().catch(error => {
  console.error(error.message)
  process.exitCode = 1
})
