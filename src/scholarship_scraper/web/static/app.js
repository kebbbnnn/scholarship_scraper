/* ScholarshipPH Almanac client controller
 * Applies modern-web-guidance patterns:
 * - Native <dialog closedby="any"> with pointerdown/pointerup fallback
 * - Sortable & responsive table via Invoker Commands (--sort), Intl.Collator, and moveBefore()
 * - Post-interaction validation syncing :user-invalid with aria-invalid & dynamic aria-describedby
 * - Location-agnostic calendar deadline handling via Temporal.PlainDate (Asia/Manila)
 * - Accessible copy button with Invoker Commands (--copy) and external role="status" bubble
 */

const MANILA_TIME_ZONE = 'Asia/Manila';
const SEARCH_DEBOUNCE_MS = 220;
const COUNT_ANIMATION_MS = 420;
const COPY_RESET_MS = 2000;

const LEVEL_LABELS = {
  SHS: 'Senior High School',
  SHS_GRADUATE: 'SHS Graduate',
  UNDERGRADUATE: 'Undergraduate',
  GRADUATE: 'Graduate',
  VOCATIONAL: 'Tech-Voc',
};

const PROVIDER_TYPE_LABELS = {
  government: 'Government',
  university: 'University',
  foundation: 'Foundation',
  private: 'Private',
  international: 'International',
};

const FREQUENCY_LABELS = {
  monthly: '/ month',
  per_semester: '/ semester',
  per_year: '/ year',
  one_time: 'one-time',
};

const RULE_TYPE_LABELS = {
  citizenship: 'Citizenship',
  minimum_gwa: 'Minimum GWA',
  education_level: 'Education level',
  max_household_income: 'Household income cap',
  eligible_regions: 'Eligible regions',
  eligible_courses: 'Eligible courses',
  special_qualification: 'Special qualification',
};

const MATCH_STATUS_META = {
  ELIGIBLE_MATCH: { label: 'Eligible', rank: 0, badgeClass: 'badge--pass', icon: 'check' },
  POTENTIAL_MATCH: { label: 'Potential', rank: 1, badgeClass: 'badge--warn', icon: 'help' },
  INELIGIBLE: { label: 'Ineligible', rank: 2, badgeClass: 'badge--fail', icon: 'x' },
};

const STATUS_META = {
  open: { label: 'Open', rank: 0, badgeClass: 'badge--status-open' },
  upcoming: { label: 'Upcoming', rank: 1, badgeClass: 'badge--warn' },
  closed: { label: 'Closed', rank: 2, badgeClass: '' },
  suspended: { label: 'Suspended', rank: 3, badgeClass: 'badge--fail' },
  unverified: { label: 'Unverified', rank: 4, badgeClass: '' },
};

const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });
const phpFormatter = new Intl.NumberFormat('en-PH', {
  style: 'currency',
  currency: 'PHP',
  maximumFractionDigits: 0,
});
const countFormatter = new Intl.NumberFormat('en-PH');
const calendarFormatter = new Intl.DateTimeFormat('en-PH', {
  month: 'short',
  day: 'numeric',
  year: 'numeric',
  timeZone: 'UTC',
});

const state = {
  allScholarships: [],
  sources: [],
  overview: null,
  filters: {
    query: '',
    providerType: '',
    educationLevel: '',
    status: '',
  },
  matchActive: false,
  matchByCycleId: new Map(),
  showIneligible: true,
  sort: {
    columnIndex: 3,
    type: 'number',
    direction: 'ascending',
  },
  hasAnimatedHero: false,
};

const dom = {};

/* ==========================================================================
   Temporal Initialization (location-agnostic PlainDate with polyfill/fallback)
   ========================================================================== */

async function ensureTemporal() {
  if (typeof globalThis.Temporal !== 'undefined') return;
  try {
    const mod = await import('https://esm.sh/temporal-polyfill@0.3.0');
    if (mod?.Temporal) {
      globalThis.Temporal = mod.Temporal;
    }
  } catch {
    // Offline or blocked CDN: calendar helpers fall back to integer Y/M/D arithmetic.
  }
}

function getTodayManilaParts() {
  if (typeof globalThis.Temporal !== 'undefined') {
    const today = globalThis.Temporal.Now.plainDateISO(MANILA_TIME_ZONE);
    return { year: today.year, month: today.month, day: today.day, plain: today };
  }
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: MANILA_TIME_ZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(new Date());
  const byType = Object.fromEntries(parts.map((p) => [p.type, Number(p.value)]));
  return { year: byType.year, month: byType.month, day: byType.day, plain: null };
}

function parsePlainDateInfo(isoDate) {
  if (!isoDate || !/^\d{4}-\d{2}-\d{2}$/.test(isoDate)) return null;
  if (typeof globalThis.Temporal !== 'undefined') {
    try {
      const plain = globalThis.Temporal.PlainDate.from(isoDate);
      const today = globalThis.Temporal.Now.plainDateISO(MANILA_TIME_ZONE);
      const diffDays = today.until(plain, { largestUnit: 'day' }).days;
      const formatted = plain.toLocaleString('en-PH', {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
      });
      const sortValue = plain.year * 10000 + plain.month * 100 + plain.day;
      return { iso: isoDate, formatted, diffDays, sortValue };
    } catch {
      return null;
    }
  }

  const [year, month, day] = isoDate.split('-').map(Number);
  const targetUtcDays = Math.floor(Date.UTC(year, month - 1, day) / 86_400_000);
  const today = getTodayManilaParts();
  const todayUtcDays = Math.floor(Date.UTC(today.year, today.month - 1, today.day) / 86_400_000);
  const formatted = calendarFormatter.format(new Date(Date.UTC(year, month - 1, day)));
  return {
    iso: isoDate,
    formatted,
    diffDays: targetUtcDays - todayUtcDays,
    sortValue: year * 10000 + month * 100 + day,
  };
}

function formatDeadlineCountdown(diffDays) {
  if (diffDays === null || diffDays === undefined) return 'Rolling / check portal';
  if (diffDays < 0) return `Closed ${Math.abs(diffDays)}d ago`;
  if (diffDays === 0) return 'Closes today (Manila)';
  if (diffDays === 1) return 'Closes tomorrow';
  return `${countFormatter.format(diffDays)} days left`;
}

function formatIsoTimestampManila(isoString) {
  if (!isoString) return 'No run logged';
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) return isoString;
  return new Intl.DateTimeFormat('en-PH', {
    timeZone: MANILA_TIME_ZONE,
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(parsed);
}

/* ==========================================================================
   SVG Icon Helpers (single consistent 1.75px stroke set, decorative only)
   ========================================================================== */

function createStatusIcon(kind) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 16 16');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '1.75');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.setAttribute('aria-hidden', 'true');
  svg.classList.add('badge__icon');

  const path = document.createElementNS(ns, 'path');
  if (kind === 'check') {
    path.setAttribute('d', 'M3.25 8.5 6.5 11.75 12.75 4.75');
  } else if (kind === 'x') {
    path.setAttribute('d', 'M4.25 4.25 11.75 11.75M11.75 4.25 4.25 11.75');
  } else if (kind === 'help') {
    path.setAttribute('d', 'M6 6.25a2.1 2.1 0 0 1 4 .75c0 1.25-2 1.5-2 2.75M8 12.25h.01');
  } else {
    path.setAttribute('d', 'M8 3.25a4.75 4.75 0 1 1 0 9.5 4.75 4.75 0 0 1 0-9.5Z');
  }
  svg.append(path);
  return svg;
}

function createBadge(text, badgeClass, iconKind) {
  const badge = document.createElement('span');
  badge.className = badgeClass ? `badge ${badgeClass}` : 'badge';
  if (iconKind) badge.append(createStatusIcon(iconKind));
  badge.append(document.createTextNode(text));
  return badge;
}

/* ==========================================================================
   Data Helpers & Safe Text Highlighting
   ========================================================================== */

function normalizeWhitespace(value) {
  return String(value || '').replace(/\s+/g, ' ').trim();
}

function computeHeadlineBenefit(scholarship) {
  const benefits = Array.isArray(scholarship.benefits) ? scholarship.benefits : [];
  if (benefits.length === 0) {
    return { primary: 'See portal', secondary: 'No structured grant logged', numericSort: 0 };
  }

  let bestAmount = 0;
  let bestBenefit = null;
  for (const benefit of benefits) {
    const amt = typeof benefit.amount === 'number' ? benefit.amount : 0;
    if (amt > bestAmount) {
      bestAmount = amt;
      bestBenefit = benefit;
    }
  }

  if (bestBenefit && bestAmount > 0) {
    const freq = FREQUENCY_LABELS[bestBenefit.frequency] || '';
    const extraCount = benefits.length - 1;
    const secondary =
      extraCount > 0
        ? `+ ${extraCount} additional benefit${extraCount === 1 ? '' : 's'}`
        : normalizeWhitespace(bestBenefit.description);
    return {
      primary: `${phpFormatter.format(bestAmount)} ${freq}`.trim(),
      secondary,
      numericSort: bestAmount,
    };
  }

  const first = benefits[0];
  return {
    primary: 'Full tuition / grant',
    secondary: normalizeWhitespace(first.description),
    numericSort: 1,
  };
}

function appendHighlightedText(container, text, queryTerms) {
  const source = String(text || '');
  if (!queryTerms.length) {
    container.textContent = source;
    return;
  }

  const escaped = queryTerms
    .map((term) => term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
    .filter(Boolean);
  if (!escaped.length) {
    container.textContent = source;
    return;
  }

  const pattern = new RegExp(`(${escaped.join('|')})`, 'gi');
  const segments = source.split(pattern);
  container.textContent = '';
  for (const segment of segments) {
    if (!segment) continue;
    const isMatch = queryTerms.some((term) => segment.toLowerCase() === term.toLowerCase());
    if (isMatch) {
      const mark = document.createElement('mark');
      mark.textContent = segment;
      container.append(mark);
    } else {
      container.append(document.createTextNode(segment));
    }
  }
}

/* ==========================================================================
   Hero Number Tick (Purposeful Stat-Led Microinteraction #1)
   ========================================================================== */

function animateCount(element, targetValue) {
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reducedMotion || state.hasAnimatedHero || targetValue <= 0) {
    element.textContent = countFormatter.format(targetValue);
    state.hasAnimatedHero = true;
    return;
  }

  state.hasAnimatedHero = true;
  const startTime = performance.now();
  const step = (now) => {
    const progress = Math.min(1, (now - startTime) / COUNT_ANIMATION_MS);
    const eased = 1 - Math.pow(1 - progress, 3);
    const current = Math.round(eased * targetValue);
    element.textContent = countFormatter.format(current);
    if (progress < 1) {
      requestAnimationFrame(step);
    } else {
      element.textContent = countFormatter.format(targetValue);
    }
  };
  requestAnimationFrame(step);
}

/* ==========================================================================
   API Fetching
   ========================================================================== */

async function fetchJson(url, options = {}) {
  const response = await fetch(url, {
    headers: { Accept: 'application/json', ...(options.headers || {}) },
    ...options,
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.error || `Request failed with status ${response.status}.`);
  }
  return payload;
}

async function loadInitialData(forceRefresh = false) {
  const suffix = forceRefresh ? '?refresh=1' : '';
  setRefreshLoading(true);
  dom.directoryError.hidden = true;

  try {
    const [scholarshipsData, statsData, sourcesData] = await Promise.all([
      fetchJson(`/api/scholarships${suffix}`),
      fetchJson(`/api/stats${suffix}`),
      fetchJson(`/api/sources${suffix}`),
    ]);

    state.allScholarships = scholarshipsData.items || [];
    state.overview = statsData;
    state.sources = sourcesData.sources || [];

    renderOverview();
    renderSources();
    renderDirectoryRows();
    dom.directorySkeleton.hidden = true;
  } catch (err) {
    dom.directorySkeleton.hidden = true;
    dom.directoryError.textContent = `Could not load scraped scholarships: ${err.message} Check your server connection and try Refresh data.`;
    dom.directoryError.hidden = false;
  } finally {
    setRefreshLoading(false);
  }
}

function setRefreshLoading(isLoading) {
  dom.refreshBtn.disabled = isLoading;
  dom.refreshBtn.dataset.state = isLoading ? 'loading' : 'idle';
  const label = dom.refreshBtn.querySelector('span');
  if (label) {
    label.textContent = isLoading ? 'Refreshing…' : 'Refresh data';
  }
}

/* ==========================================================================
   Rendering: Overview, Sources, and Directory Table
   ========================================================================== */

function renderOverview() {
  if (!state.overview) return;
  const { stats, summary, fetched_at: fetchedAt, database_label: dbLabel } = state.overview;

  dom.mastheadBackend.textContent = dbLabel || 'Connected';
  dom.mastheadUpdated.textContent = `Synced ${formatIsoTimestampManila(fetchedAt)}`;

  const headlineCount = summary?.open_cycles || summary?.total_cycles || 0;
  animateCount(dom.heroOpenCount, headlineCount);

  dom.statProviders.textContent = countFormatter.format(stats?.providers ?? 0);
  dom.statRules.textContent = countFormatter.format(stats?.eligibility_rules ?? 0);
  dom.statBenefits.textContent = countFormatter.format(stats?.scholarship_benefits ?? 0);

  const nextDeadlineInfo = parsePlainDateInfo(summary?.next_deadline);
  dom.statNextDeadline.textContent = nextDeadlineInfo ? nextDeadlineInfo.formatted : 'Rolling';

  dom.colophonText.replaceChildren(
    createStrong('ScholarshipPH Almanac.'),
    document.createTextNode(
      ` Live read-only ledger backed by ${dbLabel || 'SQLite/Turso'} (${countFormatter.format(
        summary?.total_cycles ?? 0
      )} cycles across ${countFormatter.format(
        stats?.providers ?? 0
      )} Philippine providers). Public scholarship announcements only (RA 10173 compliant; zero applicant PII). Calendar deadlines interpreted in Asia/Manila time.`
    )
  );
}

function createStrong(text) {
  const strong = document.createElement('span');
  strong.className = 'colophon__strong';
  strong.textContent = text;
  return strong;
}

function renderSources() {
  dom.sourcesList.textContent = '';
  if (!state.sources.length) {
    const empty = document.createElement('p');
    empty.className = 'section__summary';
    empty.textContent = 'No scraper sources registered in this database yet.';
    dom.sourcesList.append(empty);
    return;
  }

  for (const src of state.sources) {
    const row = document.createElement('article');
    row.className = 'source-row';

    const left = document.createElement('div');
    const head = document.createElement('div');
    head.className = 'source-row__head';

    const name = document.createElement('h3');
    name.className = 'source-row__name';
    name.textContent = src.provider_name;

    const providerLabel = PROVIDER_TYPE_LABELS[src.provider_type] || src.provider_type;
    const typeBadge = createBadge(providerLabel, '', null);
    head.append(name, typeBadge);

    const link = document.createElement('a');
    link.className = 'source-row__link';
    link.href = src.base_url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.textContent = src.base_url;

    left.append(head, link);

    const right = document.createElement('div');
    right.className = 'source-row__meta';
    const run = src.latest_run;
    const statusText = src.last_error
      ? `Error: ${src.last_error}`
      : run
        ? `Last run: ${run.status} (${run.engine_used}) · ${run.scholarships_upserted} upserted`
        : 'Seeded source · awaiting first run';
    const timeText = src.last_success_at
      ? `Checked ${formatIsoTimestampManila(src.last_success_at)}`
      : 'Not yet checked';

    const statusSpan = document.createElement('span');
    statusSpan.textContent = statusText;
    const timeSpan = document.createElement('span');
    timeSpan.className = 'tnum';
    timeSpan.textContent = timeText;
    const adapterSpan = document.createElement('span');
    adapterSpan.textContent = `adapter:${src.adapter_key}`;

    right.append(adapterSpan, statusSpan, timeSpan);
    row.append(left, right);
    dom.sourcesList.append(row);
  }
}

function getFilteredScholarships() {
  const terms = state.filters.query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return state.allScholarships.filter((item) => {
    if (state.filters.providerType && item.provider_type !== state.filters.providerType) {
      return false;
    }
    if (state.filters.status && item.status !== state.filters.status) {
      return false;
    }
    if (state.filters.educationLevel) {
      const levels = item.education_levels || [];
      if (!levels.includes(state.filters.educationLevel)) return false;
    }
    if (state.matchActive && !state.showIneligible) {
      const match = state.matchByCycleId.get(item.cycle_id);
      if (match && match.overall_status === 'INELIGIBLE') return false;
    }
    if (terms.length) {
      const haystack = [
        item.program_name,
        item.provider_name,
        item.provider_slug,
        item.description,
        item.cycle_name,
        (item.eligible_courses || []).join(' '),
        (item.eligible_regions || []).join(' '),
        (item.benefits || []).map((b) => b.description).join(' '),
        (item.requirements || []).map((r) => r.name).join(' '),
      ]
        .join(' ')
        .toLowerCase();
      if (!terms.every((t) => haystack.includes(t))) return false;
    }
    return true;
  });
}

function renderDirectoryRows() {
  const filtered = getFilteredScholarships();
  const queryTerms = state.filters.query.trim().split(/\s+/).filter(Boolean);

  dom.resultCount.textContent =
    filtered.length === state.allScholarships.length
      ? `${countFormatter.format(filtered.length)} scholarships`
      : `Showing ${countFormatter.format(filtered.length)} of ${countFormatter.format(
          state.allScholarships.length
        )} scholarships`;

  if (filtered.length === 0) {
    dom.tableRegion.hidden = true;
    dom.emptyState.hidden = false;
    return;
  }

  dom.emptyState.hidden = true;
  dom.tableRegion.hidden = false;

  const fragment = document.createDocumentFragment();
  for (const item of filtered) {
    fragment.append(buildScholarshipRow(item, queryTerms));
  }
  dom.scholarshipsTbody.replaceChildren(fragment);
  applyCurrentSort(false);
}

function buildScholarshipRow(item, queryTerms) {
  const tr = document.createElement('tr');
  tr.dataset.cycleId = item.cycle_id;

  // Column 1: Program (semantic row header <th scope="row">)
  const th = document.createElement('th');
  th.scope = 'row';
  th.dataset.value = item.program_name;

  const titleBtn = document.createElement('button');
  titleBtn.type = 'button';
  titleBtn.className = 'program-trigger';
  titleBtn.dataset.inspectCycleId = item.cycle_id;
  appendHighlightedText(titleBtn, item.program_name, queryTerms);

  const meta = document.createElement('div');
  meta.className = 'program-meta';
  const levelsText = (item.education_levels || [])
    .map((lvl) => LEVEL_LABELS[lvl] || lvl)
    .join(' · ');
  const regionsText = (item.eligible_regions || ['NATIONAL']).join(', ');
  meta.textContent = `${levelsText || 'General'} · ${regionsText}`;

  const desc = document.createElement('p');
  desc.className = 'program-desc';
  const cleanDesc = normalizeWhitespace(item.description);
  const clippedDesc = cleanDesc.length > 150 ? `${cleanDesc.slice(0, 147)}…` : cleanDesc;
  appendHighlightedText(desc, clippedDesc, queryTerms);

  const rowActions = document.createElement('div');
  rowActions.className = 'row-actions';
  const inspectBtn = document.createElement('button');
  inspectBtn.type = 'button';
  inspectBtn.className = 'row-inspect-btn';
  inspectBtn.dataset.inspectCycleId = item.cycle_id;
  inspectBtn.textContent = 'Inspect details';
  rowActions.append(inspectBtn);

  th.append(titleBtn, meta, desc, rowActions);

  // Column 2: Provider
  const tdProvider = document.createElement('td');
  tdProvider.dataset.value = item.provider_name;
  const provName = document.createElement('span');
  provName.className = 'cell-primary';
  appendHighlightedText(provName, item.provider_name, queryTerms);
  const provType = document.createElement('span');
  provType.className = 'cell-secondary';
  provType.textContent = `${PROVIDER_TYPE_LABELS[item.provider_type] || item.provider_type} · ${item.cycle_name}`;
  tdProvider.append(provName, provType);

  // Column 3: Headline Benefit
  const tdBenefit = document.createElement('td');
  const benefitInfo = computeHeadlineBenefit(item);
  tdBenefit.dataset.value = String(benefitInfo.numericSort);
  const benPrimary = document.createElement('span');
  benPrimary.className = 'cell-primary tnum';
  benPrimary.textContent = benefitInfo.primary;
  const benSecondary = document.createElement('span');
  benSecondary.className = 'cell-secondary';
  benSecondary.textContent =
    benefitInfo.secondary.length > 84
      ? `${benefitInfo.secondary.slice(0, 81)}…`
      : benefitInfo.secondary;
  tdBenefit.append(benPrimary, benSecondary);

  // Column 4: Deadline (location-agnostic PlainDate)
  const tdDeadline = document.createElement('td');
  const dateInfo = parsePlainDateInfo(item.application_deadline);
  tdDeadline.dataset.value = dateInfo ? String(dateInfo.sortValue) : '99999999';
  if (dateInfo) {
    const timeEl = document.createElement('time');
    timeEl.className = 'deadline-date';
    timeEl.dateTime = dateInfo.iso;
    timeEl.textContent = dateInfo.formatted;
    const countdown = document.createElement('span');
    countdown.className = 'deadline-countdown';
    countdown.textContent = formatDeadlineCountdown(dateInfo.diffDays);
    tdDeadline.append(timeEl, countdown);
  } else {
    const rolling = document.createElement('span');
    rolling.className = 'deadline-date';
    rolling.textContent = 'Rolling';
    const note = document.createElement('span');
    note.className = 'deadline-countdown';
    note.textContent = 'Check official portal';
    tdDeadline.append(rolling, note);
  }

  // Column 5: Status & Match
  const tdStatus = document.createElement('td');
  const statusStack = document.createElement('div');
  statusStack.className = 'status-stack';

  const statusMeta = STATUS_META[item.status] || STATUS_META.unverified;
  const statusIcon = item.status === 'open' ? 'check' : item.status === 'closed' ? 'x' : 'dot';
  statusStack.append(createBadge(statusMeta.label, statusMeta.badgeClass, statusIcon));

  const matchResult = state.matchActive ? state.matchByCycleId.get(item.cycle_id) : null;
  if (matchResult) {
    const mMeta = MATCH_STATUS_META[matchResult.overall_status] || MATCH_STATUS_META.POTENTIAL_MATCH;
    statusStack.append(createBadge(mMeta.label, mMeta.badgeClass, mMeta.icon));
    tdStatus.dataset.value = String(mMeta.rank);
  } else {
    tdStatus.dataset.value = String(statusMeta.rank);
  }

  const ruleCount = document.createElement('span');
  ruleCount.className = 'cell-secondary';
  ruleCount.textContent = `${(item.eligibility_rules || []).length} rules · ${(item.requirements || []).length} docs`;
  statusStack.append(ruleCount);

  tdStatus.append(statusStack);

  tr.append(th, tdProvider, tdBenefit, tdDeadline, tdStatus);
  return tr;
}

/* ==========================================================================
   Sortable Table (Invoker Commands --sort + moveBefore + Intl.Collator)
   ========================================================================== */

function setupTableSorting() {
  const table = dom.scholarshipsTable;

  table.addEventListener('command', (event) => {
    if (event.command === '--sort' && event.source) {
      sortByHeaderButton(event.source);
    }
  });

  // Fallback ONLY when Invoker Commands are unsupported (prevents double-sorting)
  if (!('commandForElement' in HTMLButtonElement.prototype)) {
    for (const button of table.tHead.querySelectorAll('button[command="--sort"]')) {
      button.addEventListener('click', () => sortByHeaderButton(button));
    }
  }

  dom.mobileSortSelect.addEventListener('change', () => {
    const [key, dir] = dom.mobileSortSelect.value.split(':');
    const th = table.tHead.querySelector(`th[data-sort-key="${key}"]`);
    if (!th) return;
    const direction = dir === 'desc' ? 'descending' : 'ascending';
    setActiveSortHeader(th, direction);
    applyCurrentSort(true, th.textContent.trim());
  });
}

function sortByHeaderButton(button) {
  const th = button.closest('th');
  if (!th) return;
  const current = th.getAttribute('aria-sort');
  const nextDirection = current === 'ascending' ? 'descending' : 'ascending';
  setActiveSortHeader(th, nextDirection);
  syncMobileSortSelect(th.dataset.sortKey, nextDirection);
  applyCurrentSort(true, button.textContent.trim());
}

function setActiveSortHeader(activeTh, direction) {
  for (const header of dom.scholarshipsTable.tHead.rows[0].cells) {
    header.removeAttribute('aria-sort');
  }
  activeTh.setAttribute('aria-sort', direction);
  state.sort = {
    columnIndex: activeTh.cellIndex,
    type: activeTh.dataset.type || 'text',
    direction,
  };
}

function syncMobileSortSelect(sortKey, direction) {
  const suffix = direction === 'descending' ? 'desc' : 'asc';
  const candidate = `${sortKey}:${suffix}`;
  if ([...dom.mobileSortSelect.options].some((opt) => opt.value === candidate)) {
    dom.mobileSortSelect.value = candidate;
  }
}

function applyCurrentSort(announce = false, columnLabel = '') {
  const tbody = dom.scholarshipsTbody;
  const rows = [...tbody.rows];
  if (rows.length <= 1) return;

  const { columnIndex, type, direction } = state.sort;
  const factor = direction === 'ascending' ? 1 : -1;

  const keyed = rows.map((row) => {
    const cell = row.cells[columnIndex];
    const raw = cell?.dataset.value ?? cell?.textContent.trim() ?? '';
    return {
      row,
      val: type === 'number' ? Number(raw) : raw,
    };
  });

  keyed.sort((a, b) =>
    factor * (type === 'number' ? a.val - b.val : collator.compare(a.val, b.val))
  );

  const orderedRows = keyed.map((entry) => entry.row);
  const reorderDom = () => {
    for (const row of orderedRows) {
      if (typeof tbody.moveBefore === 'function') {
        tbody.moveBefore(row, null);
      } else {
        tbody.append(row);
      }
    }
  };

  reorderDom();

  if (announce) {
    dom.tableSortStatus.textContent = `Sorted by ${columnLabel || 'column'}, ${direction}, ${rows.length} scholarships`;
  }
}

/* ==========================================================================
   Scholarship Detail Modal (<dialog closedby="any"> + fallback)
   ========================================================================== */

function setupDialog() {
  const dialog = dom.dialog;

  dialog.addEventListener('close', () => {
    dialog.returnValue = '';
  });

  // Safari fallback for closedby="any" (pointerdown + pointerup outside content rect)
  if (!('closedBy' in HTMLDialogElement.prototype)) {
    const isOutside = (event) => {
      const rect = dialog.getBoundingClientRect();
      return (
        event.clientX < rect.left ||
        event.clientX > rect.right ||
        event.clientY < rect.top ||
        event.clientY > rect.bottom
      );
    };
    let pressedOutside = false;
    dialog.addEventListener('pointerdown', (event) => {
      pressedOutside = isOutside(event);
    });
    dialog.addEventListener('pointerup', (event) => {
      if (pressedOutside && isOutside(event)) {
        dialog.close();
      }
      pressedOutside = false;
    });
  }
}

function openScholarshipDetail(cycleId) {
  const item = state.allScholarships.find((s) => s.cycle_id === cycleId);
  if (!item) return;

  dom.dialogTitle.textContent = item.program_name;
  const provType = PROVIDER_TYPE_LABELS[item.provider_type] || item.provider_type;
  dom.dialogProviderMeta.textContent = `${item.provider_name} · ${provType} · ${item.cycle_name}`;

  const body = dom.dialogBody;
  body.textContent = '';

  // Fact summary grid
  const summaryGrid = document.createElement('dl');
  summaryGrid.className = 'dialog__summary-grid';
  const deadlineInfo = parsePlainDateInfo(item.application_deadline);
  const verificationRaw = String(item.verification_status || 'unverified');
  const verificationLabel =
    verificationRaw.charAt(0).toUpperCase() + verificationRaw.slice(1).toLowerCase();
  const facts = [
    ['Deadline', deadlineInfo ? `${deadlineInfo.formatted} (${formatDeadlineCountdown(deadlineInfo.diffDays)})` : 'Rolling / check portal'],
    ['Application Status', (STATUS_META[item.status]?.label || item.status)],
    ['Verification', verificationLabel],
    ['Confidence', `${Math.round((item.confidence ?? 0) * 100)}%`],
  ];
  for (const [label, value] of facts) {
    const box = document.createElement('div');
    const dt = document.createElement('dt');
    dt.className = 'dialog__fact-label';
    dt.textContent = label;
    const dd = document.createElement('dd');
    dd.className = 'dialog__fact-val tnum';
    dd.textContent = value;
    box.append(dt, dd);
    summaryGrid.append(box);
  }
  body.append(summaryGrid);

  // Description
  const desc = document.createElement('p');
  desc.className = 'dialog__description';
  desc.textContent = normalizeWhitespace(item.description);
  body.append(desc);

  // Eligibility Match Evaluation Breakdown (if profile active)
  const match = state.matchActive ? state.matchByCycleId.get(item.cycle_id) : null;
  if (match) {
    const matchSection = document.createElement('section');
    const h2 = document.createElement('h2');
    h2.className = 'dialog__section-title';
    const meta = MATCH_STATUS_META[match.overall_status] || MATCH_STATUS_META.POTENTIAL_MATCH;
    h2.textContent = `Your eligibility assessment — ${meta.label}`;
    matchSection.append(h2);

    const list = document.createElement('ul');
    list.className = 'detail-list';
    for (const res of match.results || []) {
      const li = document.createElement('li');
      li.className = 'detail-list__item';
      const top = document.createElement('div');
      top.className = 'detail-list__top';
      const rName = document.createElement('span');
      rName.className = 'detail-list__name';
      rName.textContent = RULE_TYPE_LABELS[res.rule_type] || res.rule_type;
      const badgeClass =
        res.status === 'PASS' ? 'badge--pass' : res.status === 'FAIL' ? 'badge--fail' : 'badge--warn';
      const iconKind =
        res.status === 'PASS' ? 'check' : res.status === 'FAIL' ? 'x' : 'help';
      top.append(rName, createBadge(res.status, badgeClass, iconKind));
      const note = document.createElement('p');
      note.className = 'detail-list__note';
      note.textContent = res.explanation;
      li.append(top, note);
      list.append(li);
    }
    matchSection.append(list);
    body.append(matchSection);
  }

  // Benefits Breakdown
  const benefitsSection = document.createElement('section');
  const benTitle = document.createElement('h2');
  benTitle.className = 'dialog__section-title';
  benTitle.textContent = `Benefits (${(item.benefits || []).length})`;
  benefitsSection.append(benTitle);

  const benList = document.createElement('ul');
  benList.className = 'detail-list';
  for (const benefit of item.benefits || []) {
    const li = document.createElement('li');
    li.className = 'detail-list__item';
    const top = document.createElement('div');
    top.className = 'detail-list__top';
    const name = document.createElement('span');
    name.className = 'detail-list__name';
    name.textContent = benefit.benefit_type.replaceAll('_', ' ');
    const amount = document.createElement('span');
    amount.className = 'detail-list__amount';
    amount.textContent =
      typeof benefit.amount === 'number'
        ? `${phpFormatter.format(benefit.amount)} ${FREQUENCY_LABELS[benefit.frequency] || ''}`.trim()
        : 'Full / varies';
    top.append(name, amount);
    const note = document.createElement('p');
    note.className = 'detail-list__note';
    note.textContent = normalizeWhitespace(benefit.description);
    li.append(top, note);
    benList.append(li);
  }
  benefitsSection.append(benList);
  body.append(benefitsSection);

  // Structured Eligibility Rules with Source Evidence
  const rulesSection = document.createElement('section');
  const rulesTitle = document.createElement('h2');
  rulesTitle.className = 'dialog__section-title';
  rulesTitle.textContent = `Eligibility rules (${(item.eligibility_rules || []).length})`;
  rulesSection.append(rulesTitle);

  const rulesList = document.createElement('ul');
  rulesList.className = 'detail-list';
  for (const rule of item.eligibility_rules || []) {
    const li = document.createElement('li');
    li.className = 'detail-list__item';
    const top = document.createElement('div');
    top.className = 'detail-list__top';
    const rName = document.createElement('span');
    rName.className = 'detail-list__name';
    rName.textContent = RULE_TYPE_LABELS[rule.rule_type] || rule.rule_type;
    const rVal = document.createElement('span');
    rVal.className = 'detail-list__rule-val';
    rVal.textContent = formatRuleValue(rule.rule_type, rule.value);
    top.append(rName, rVal);
    const evidence = document.createElement('p');
    evidence.className = 'detail-list__note';
    evidence.textContent = normalizeWhitespace(rule.evidence);
    li.append(top, evidence);
    rulesList.append(li);
  }
  rulesSection.append(rulesList);
  body.append(rulesSection);

  // Documentary Requirements
  const reqSection = document.createElement('section');
  const reqTitle = document.createElement('h2');
  reqTitle.className = 'dialog__section-title';
  reqTitle.textContent = `Documentary requirements (${(item.requirements || []).length})`;
  reqSection.append(reqTitle);

  const reqList = document.createElement('ul');
  reqList.className = 'detail-list';
  for (const req of item.requirements || []) {
    const li = document.createElement('li');
    li.className = 'detail-list__item';
    const name = document.createElement('span');
    name.className = 'detail-list__name';
    name.textContent = req.name;
    const note = document.createElement('p');
    note.className = 'detail-list__note';
    note.textContent = normalizeWhitespace(req.description);
    li.append(name, note);
    reqList.append(li);
  }
  reqSection.append(reqList);
  body.append(reqSection);

  // Eligible Courses & Regions tags
  if ((item.eligible_courses || []).length > 0 || (item.eligible_regions || []).length > 0) {
    const scopeSection = document.createElement('section');
    const scopeTitle = document.createElement('h2');
    scopeTitle.className = 'dialog__section-title';
    scopeTitle.textContent = 'Supported courses & regions';
    scopeSection.append(scopeTitle);

    const tags = document.createElement('div');
    tags.className = 'tag-row';
    for (const region of item.eligible_regions || []) {
      const tag = document.createElement('span');
      tag.className = 'tag';
      tag.textContent = `Region: ${region}`;
      tags.append(tag);
    }
    for (const course of item.eligible_courses || []) {
      const tag = document.createElement('span');
      tag.className = 'tag';
      tag.textContent = course;
      tags.append(tag);
    }
    scopeSection.append(tags);
    body.append(scopeSection);
  }

  // Portal URL & Copy target
  const portalUrl = item.application_url || '';
  dom.dialogPortalUrlValue.textContent = portalUrl;
  if (portalUrl) {
    dom.dialogApplyLink.href = portalUrl;
    dom.dialogApplyLink.hidden = false;
    dom.dialogCopyUrlBtn.disabled = false;
  } else {
    dom.dialogApplyLink.hidden = true;
    dom.dialogCopyUrlBtn.disabled = true;
  }

  dom.dialog.showModal();
}

function formatRuleValue(ruleType, value) {
  if (ruleType === 'minimum_gwa') {
    const numeric = typeof value === 'object' && value !== null ? value.value : value;
    return `≥ ${numeric}%`;
  }
  if (ruleType === 'max_household_income') {
    return `≤ ${phpFormatter.format(Number(value))}`;
  }
  if (Array.isArray(value)) {
    return value.map((v) => LEVEL_LABELS[v] || v).join(', ');
  }
  return String(value ?? '');
}

/* ==========================================================================
   Accessible Copy Button (Invoker Commands --copy + external role="status")
   ========================================================================== */

function setupCopyButtons() {
  const timers = new WeakMap();
  let lastMessage = '';

  function reportCopy(button, ok) {
    const tip = button.nextElementSibling;
    if (!tip) return;
    clearTimeout(timers.get(button));
    button.removeAttribute('data-copied');
    button.removeAttribute('data-failed');

    let message = ok ? 'Copied portal link' : 'Copy failed';
    if (message === lastMessage) message += '\u00A0';
    lastMessage = message;

    tip.textContent = '';
    void button.offsetWidth;
    button.setAttribute(ok ? 'data-copied' : 'data-failed', '');
    requestAnimationFrame(() => {
      tip.textContent = message;
    });

    timers.set(
      button,
      setTimeout(() => {
        button.removeAttribute('data-copied');
        button.removeAttribute('data-failed');
        tip.textContent = '';
      }, COPY_RESET_MS)
    );
  }

  async function runCopy(button, target) {
    const text = target.matches('input, textarea') ? target.value : target.textContent.trim();
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      reportCopy(button, true);
    } catch {
      reportCopy(button, false);
    }
  }

  document.addEventListener(
    'command',
    (event) => {
      if (event.command === '--copy' && event.source && event.target) {
        runCopy(event.source, event.target);
      }
    },
    true
  );

  // Register fallback click handler ONLY when Invoker Commands are unsupported
  if (!('CommandEvent' in window)) {
    document.addEventListener('click', (event) => {
      if (event.defaultPrevented) return;
      const button = event.target.closest('button[command="--copy"]');
      if (!button) return;
      const target = document.getElementById(button.getAttribute('commandfor'));
      if (target) runCopy(button, target);
    });
  }
}

/* ==========================================================================
   Post-Interaction Validation + Accessible ARIA Sync (modern-web-guidance)
   ========================================================================== */

function setupFormValidation(form) {
  const linkError = (el, shown) => {
    const errorId = el.dataset.error;
    if (!errorId) return;
    const ids = (el.getAttribute('aria-describedby') || '')
      .split(/\s+/)
      .filter((id) => id && id !== errorId);
    if (shown) ids.push(errorId);
    if (ids.length) el.setAttribute('aria-describedby', ids.join(' '));
    else el.removeAttribute('aria-describedby');
  };

  const announcer = document.createElement('div');
  announcer.setAttribute('aria-live', 'polite');
  announcer.classList.add('visually-hidden');
  document.body.append(announcer);

  let announceTimer;
  let announcedField;

  const spokenText = (node) => {
    const copy = node.cloneNode(true);
    copy.querySelectorAll('[aria-hidden="true"]').forEach((n) => n.remove());
    copy.querySelectorAll('[role="img"][aria-label]').forEach((n) => {
      n.replaceWith(`${n.getAttribute('aria-label')}: `);
    });
    return copy.textContent.replace(/\s+/g, ' ').trim();
  };

  const announceError = (el) => {
    const errorEl = document.getElementById(el.dataset.error);
    if (!errorEl) return;
    const label = el.labels?.[0] ? `${spokenText(el.labels[0])}: ` : '';
    clearTimeout(announceTimer);
    announcer.textContent = '';
    announcedField = el;
    announceTimer = setTimeout(() => {
      announcer.textContent = label + spokenText(errorEl);
    }, 500);
  };

  const supportsUserInvalid = CSS.supports('selector(:user-invalid)');
  const dirtyState = new WeakMap();
  const flagged = new WeakSet();
  const announced = new WeakSet();

  const isFieldInvalid = (el) => {
    if (supportsUserInvalid) {
      return el.matches(':user-invalid');
    }
    const tracking = dirtyState.get(el);
    return Boolean(tracking?.hasBlurred && tracking?.hasInteracted && !el.validity.valid);
  };

  const syncAria = (el, shouldAnnounce = false) => {
    if (!el.matches?.('input, select, textarea')) return;
    const invalid = isFieldInvalid(el);

    if (!supportsUserInvalid) {
      const tracking = dirtyState.get(el);
      const engaged = Boolean(tracking?.hasBlurred && tracking?.hasInteracted);
      el.classList.toggle('user-invalid-fallback', engaged && !el.validity.valid);
      el.classList.toggle('user-valid-fallback', engaged && el.validity.valid);
    }

    if (invalid) {
      if (shouldAnnounce && !announced.has(el)) {
        announceError(el);
        announced.add(el);
      }
      el.setAttribute('aria-invalid', 'true');
      linkError(el, true);
      flagged.add(el);
    } else if (flagged.has(el) || el.getAttribute('aria-invalid') !== 'true') {
      el.setAttribute('aria-invalid', 'false');
      linkError(el, false);
      flagged.delete(el);
      announced.delete(el);
      if (announcedField === el) {
        clearTimeout(announceTimer);
        announcer.textContent = '';
      }
    }
  };

  form.querySelectorAll('input, select, textarea').forEach((el) => syncAria(el));

  form.addEventListener(
    'blur',
    (e) => {
      if (!supportsUserInvalid && e.target.checkValidity) {
        const st = dirtyState.get(e.target) || { hasInteracted: false, hasBlurred: false };
        st.hasBlurred = true;
        dirtyState.set(e.target, st);
      }
      syncAria(e.target, true);
    },
    true
  );

  form.addEventListener('input', (e) => {
    if (!supportsUserInvalid && e.target.checkValidity) {
      const st = dirtyState.get(e.target) || { hasInteracted: false, hasBlurred: false };
      st.hasInteracted = true;
      dirtyState.set(e.target, st);
    }
    if (e.target.hasAttribute('aria-invalid')) syncAria(e.target);
  });

  form.addEventListener(
    'change',
    (e) => {
      if (!supportsUserInvalid && e.target.checkValidity) {
        const st = dirtyState.get(e.target) || { hasInteracted: false, hasBlurred: false };
        st.hasInteracted = true;
        dirtyState.set(e.target, st);
      }
      syncAria(e.target, true);
    },
    true
  );

  form.addEventListener(
    'invalid',
    (e) => {
      if (!supportsUserInvalid) {
        dirtyState.set(e.target, { hasInteracted: true, hasBlurred: true });
      }
      announced.add(e.target);
      syncAria(e.target);
    },
    true
  );

  form.addEventListener('reset', () => {
    setTimeout(() => {
      for (const el of form.elements) {
        dirtyState.delete(el);
        el.classList?.remove('user-invalid-fallback', 'user-valid-fallback');
        syncAria(el);
      }
    });
  });

  return {
    forceValidateAll() {
      let firstInvalid = null;
      for (const el of form.elements) {
        if (!el.matches?.('input, select, textarea')) continue;
        if (!el.validity.valid) {
          if (!firstInvalid) firstInvalid = el;
          dirtyState.set(el, { hasInteracted: true, hasBlurred: true });
          if (!supportsUserInvalid) el.classList.add('user-invalid-fallback');
          el.setAttribute('aria-invalid', 'true');
          linkError(el, true);
          flagged.add(el);
        }
      }
      if (firstInvalid) firstInvalid.focus();
      return firstInvalid === null;
    },
  };
}

/* ==========================================================================
   Eligibility Matcher Submission
   ========================================================================== */

function setupEligibilityMatcher() {
  const validator = setupFormValidation(dom.eligibilityForm);

  dom.eligibilityForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    dom.matcherError.hidden = true;

    if (!dom.eligibilityForm.checkValidity()) {
      validator.forceValidateAll();
      return;
    }

    const formData = new FormData(dom.eligibilityForm);
    const payload = {
      citizenship: formData.get('citizenship') || 'FILIPINO',
      education_level: formData.get('education_level') || null,
      gwa: formData.get('gwa') || null,
      annual_household_income: formData.get('annual_household_income') || null,
      region: formData.get('region') || null,
      preferred_course: formData.get('preferred_course') || null,
    };

    dom.matchSubmitBtn.disabled = true;
    dom.matchSubmitBtn.dataset.state = 'loading';
    dom.matchSubmitBtn.textContent = 'Evaluating…';

    try {
      const result = await fetchJson('/api/match', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      state.matchActive = true;
      state.matchByCycleId = new Map((result.matches || []).map((m) => [m.cycle_id, m]));
      renderMatchSummary(result.counts);

      // Sort directory by match priority automatically
      const statusTh = dom.scholarshipsTable.tHead.querySelector('th[data-sort-key="status"]');
      if (statusTh) {
        setActiveSortHeader(statusTh, 'ascending');
        syncMobileSortSelect('status', 'ascending');
      }
      renderDirectoryRows();
      document.getElementById('directory-section').scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) {
      dom.matcherError.textContent = `Could not evaluate eligibility: ${err.message}`;
      dom.matcherError.hidden = false;
    } finally {
      dom.matchSubmitBtn.disabled = false;
      dom.matchSubmitBtn.dataset.state = 'idle';
      dom.matchSubmitBtn.textContent = 'Evaluate eligibility';
    }
  });

  dom.eligibilityForm.addEventListener('reset', () => {
    state.matchActive = false;
    state.matchByCycleId.clear();
    dom.matchSummary.hidden = true;
    dom.matcherError.hidden = true;
    const deadlineTh = dom.scholarshipsTable.tHead.querySelector('th[data-sort-key="deadline"]');
    if (deadlineTh) {
      setActiveSortHeader(deadlineTh, 'ascending');
      syncMobileSortSelect('deadline', 'ascending');
    }
    renderDirectoryRows();
  });

  dom.showIneligibleToggle.addEventListener('change', () => {
    state.showIneligible = dom.showIneligibleToggle.checked;
    if (state.matchActive) {
      renderDirectoryRows();
    }
  });
}

function renderMatchSummary(counts) {
  dom.matchSummaryCounts.textContent = '';
  dom.matchSummaryCounts.append(
    createBadge(`${counts?.eligible ?? 0} Eligible`, 'badge--pass', 'check'),
    createBadge(`${counts?.potential ?? 0} Potential`, 'badge--warn', 'help'),
    createBadge(`${counts?.ineligible ?? 0} Ineligible`, 'badge--fail', 'x')
  );
  dom.matchSummary.hidden = false;
}

/* ==========================================================================
   Filter Controls & Event Delegation
   ========================================================================== */

function setupFiltersAndInteractions() {
  let searchTimer;
  dom.searchInput.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.filters.query = dom.searchInput.value;
      renderDirectoryRows();
    }, SEARCH_DEBOUNCE_MS);
  });

  dom.levelFilter.addEventListener('change', () => {
    state.filters.educationLevel = dom.levelFilter.value;
    renderDirectoryRows();
  });

  dom.statusFilter.addEventListener('change', () => {
    state.filters.status = dom.statusFilter.value;
    renderDirectoryRows();
  });

  for (const chip of dom.providerChips) {
    chip.addEventListener('click', () => {
      const selected = chip.dataset.providerType || '';
      state.filters.providerType = selected;
      for (const c of dom.providerChips) {
        c.setAttribute('aria-pressed', String(c === chip));
      }
      renderDirectoryRows();
    });
  }

  dom.resetFiltersBtn.addEventListener('click', () => {
    state.filters = { query: '', providerType: '', educationLevel: '', status: '' };
    dom.searchInput.value = '';
    dom.levelFilter.value = '';
    dom.statusFilter.value = '';
    for (const c of dom.providerChips) {
      c.setAttribute('aria-pressed', String(c.dataset.providerType === ''));
    }
    if (state.matchActive && !state.showIneligible) {
      state.showIneligible = true;
      dom.showIneligibleToggle.checked = true;
    }
    renderDirectoryRows();
  });

  dom.refreshBtn.addEventListener('click', () => {
    loadInitialData(true);
  });

  // Delegated click handler for opening detail dialog
  dom.scholarshipsTbody.addEventListener('click', (event) => {
    const trigger = event.target.closest('[data-inspect-cycle-id]');
    if (!trigger) return;
    openScholarshipDetail(trigger.dataset.inspectCycleId);
  });
}

/* ==========================================================================
   Bootstrap
   ========================================================================== */

function cacheDom() {
  dom.mastheadBackend = document.getElementById('masthead-backend');
  dom.mastheadUpdated = document.getElementById('masthead-updated');
  dom.heroOpenCount = document.getElementById('hero-open-count');
  dom.statProviders = document.getElementById('stat-providers');
  dom.statRules = document.getElementById('stat-rules');
  dom.statBenefits = document.getElementById('stat-benefits');
  dom.statNextDeadline = document.getElementById('stat-next-deadline');
  dom.refreshBtn = document.getElementById('refresh-db-btn');

  dom.searchInput = document.getElementById('search-input');
  dom.levelFilter = document.getElementById('level-filter');
  dom.statusFilter = document.getElementById('status-filter');
  dom.providerChips = [...document.querySelectorAll('.chip[data-provider-type]')];
  dom.resultCount = document.getElementById('result-count');
  dom.mobileSortSelect = document.getElementById('mobile-sort-select');

  dom.directoryError = document.getElementById('directory-error');
  dom.directorySkeleton = document.getElementById('directory-skeleton');
  dom.tableRegion = document.getElementById('table-region');
  dom.scholarshipsTable = document.getElementById('scholarships-table');
  dom.scholarshipsTbody = document.getElementById('scholarships-tbody');
  dom.tableSortStatus = document.getElementById('table-sort-status');
  dom.emptyState = document.getElementById('empty-state');
  dom.resetFiltersBtn = document.getElementById('reset-filters-btn');

  dom.eligibilityForm = document.getElementById('eligibility-form');
  dom.matchSubmitBtn = document.getElementById('match-submit-btn');
  dom.showIneligibleToggle = document.getElementById('show-ineligible-toggle');
  dom.matcherError = document.getElementById('matcher-error');
  dom.matchSummary = document.getElementById('match-summary');
  dom.matchSummaryCounts = document.getElementById('match-summary-counts');

  dom.sourcesList = document.getElementById('sources-list');
  dom.colophonText = document.getElementById('colophon-text');

  dom.dialog = document.getElementById('scholarship-dialog');
  dom.dialogTitle = document.getElementById('dialog-program-title');
  dom.dialogProviderMeta = document.getElementById('dialog-provider-meta');
  dom.dialogBody = document.getElementById('dialog-body');
  dom.dialogPortalUrlValue = document.getElementById('dialog-portal-url-value');
  dom.dialogCopyUrlBtn = document.getElementById('dialog-copy-url-btn');
  dom.dialogApplyLink = document.getElementById('dialog-apply-link');
}

async function init() {
  cacheDom();
  setupTableSorting();
  setupDialog();
  setupCopyButtons();
  setupEligibilityMatcher();
  setupFiltersAndInteractions();
  await ensureTemporal();
  await loadInitialData(false);
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init, { once: true });
} else {
  init();
}
