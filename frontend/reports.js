(() => {
  const API = 'http://127.0.0.1:8000';
  const $ = id => document.getElementById(id);
  const username = localStorage.getItem('currentUser');
  if (!username) { window.location.replace('index.html'); return; }

  $('adminUsername').textContent = username;
  $('reportUsername').value = username;
  $('menuBtn')?.addEventListener('click', () => $('sidebar').classList.toggle('open'));

  let authHeader = null; 
  let busy = false;

  function message(text, isError = false) {
    const el = $('reportMessage');
    el.textContent = text;
    el.classList.toggle('hidden', !text);
    el.style.color = isError ? '#b42318' : '#176534';
  }

  function clearAccess() {
    authHeader = null;
    $('reportDashboard').classList.add('hidden');
    $('reportAuthSection').classList.remove('hidden');
  }

  function makeBasic(user, password) {
    const bytes = new TextEncoder().encode(`${user}:${password}`);
    let raw = '';
    for (const byte of bytes) raw += String.fromCharCode(byte);
    return 'Basic ' + btoa(raw);
  }

  function filters() {
    const params = new URLSearchParams();
    const from = $('reportDateFrom').value;
    const to = $('reportDateTo').value;
    const service = $('reportService').value;
    if (from && to && from > to) throw new Error('From date must be before To date.');
    if (from) params.set('date_from', from);
    if (to) params.set('date_to', to);
    if (service) params.set('service_id', service);
    return params.toString();
  }

  async function request(path) {
    const response = await fetch(API + path, {
      headers: { Authorization: authHeader || '' },
      cache: 'no-store'
    });
    if (!response.ok) {
      let detail = `Request failed (HTTP ${response.status}).`;
      try { const body = await response.json(); if (typeof body.detail === 'string') detail = body.detail; } catch (_) {}
      if (response.status === 401 || response.status === 403) clearAccess();
      throw new Error(detail);
    }
    return response;
  }

  async function loadServices() {
    const response = await fetch(API + '/services');
    if (!response.ok) throw new Error('Cannot load service list');
    const services = await response.json();
    const select = $('reportService');
    select.replaceChildren();
    const all = document.createElement('option'); all.value = ''; all.textContent = 'All services';
    select.append(all);
    for (const service of services) {
      const option = document.createElement('option');
      option.value = service.id; option.textContent = service.name;
      select.append(option);
    }
  }

  const fmtWait = value => value == null ? 'Not recorded' : `${value} min`;
  const fmtTime = value => value ? new Date(value).toLocaleString() : '—';
  const makeCell = (row, value) => {
    const td = document.createElement('td'); td.textContent = String(value ?? '—');
    row.append(td);
  };

  function draw(report) {
    const s = report.summary;
    $('statParticipations').textContent = s.total_participations;
    $('statPatients').textContent = s.unique_patients;
    $('statServed').textContent = s.served;
    $('statAverageWait').textContent = fmtWait(s.average_actual_wait_min);

    const serviceBody = $('serviceReportRows'); serviceBody.replaceChildren();
    for (const item of report.services) {
      const row = document.createElement('tr');
      for (const value of [item.service_name, `${item.expected_duration} min`, item.queue_status,
        item.total_participations, item.served, item.waiting, fmtWait(item.average_actual_wait_min)]) {
        makeCell(row, value);
      }
      serviceBody.append(row);
    }
    if (!report.services.length) {
      const row = document.createElement('tr'); const cell = document.createElement('td');
      cell.colSpan = 7; cell.textContent = 'No matching services.'; row.append(cell); serviceBody.append(row);
    }

    const participationBody = $('participationReportRows'); participationBody.replaceChildren();
    const visible = report.participations.slice(0, 250);
    for (const item of visible) {
      const row = document.createElement('tr');
      for (const value of [item.patient_name, item.ticket, item.service_name, item.status,
        fmtTime(item.joined_at), fmtTime(item.service_started_at), fmtTime(item.ended_at),
        fmtWait(item.actual_wait_min)]) {
        makeCell(row, value);
      }
      participationBody.append(row);
    }
    if (!visible.length) {
      const row = document.createElement('tr'); const cell = document.createElement('td');
      cell.colSpan = 8; cell.textContent = 'No participation records match these filters.';
      row.append(cell); participationBody.append(row);
    }
    $('reportRowCount').textContent = `Showing ${visible.length} of ${report.participations.length} records. CSV export includes all matching records.`;
  }

  async function generateReport() {
    if (busy) return;
    busy = true;
    message('Generating report...');
    try {
      const query = filters();
      const response = await request('/reports/summary' + (query ? '?' + query : ''));
      const data = await response.json();
      draw(data);
      $('reportDashboard').classList.remove('hidden');
      $('reportAuthSection').classList.add('hidden');
      message('Report generated successfully.');
    } catch (error) { message(error.message, true); }
    finally { busy = false; }
  }

  async function download(path, filename) {
    if (busy) return;
    busy = true;
    try {
      const query = filters();
      const response = await request(path + (query ? '?' + query : ''));
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a'); a.href = url; a.download = filename;
      document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 3000);
      message(filename + ' downloaded.');
    } catch (error) { message(error.message, true); }
    finally { busy = false; }
  }

  $('reportAuthForm').addEventListener('submit', async event => {
    event.preventDefault();
    const user = $('reportUsername').value.trim();
    authHeader = makeBasic(user, $('reportPassword').value);
    $('reportPassword').value = '';
    if (!user) { clearAccess(); message('Enter an administrator username.', true); return; }
    await generateReport();
  });
  $('reportFiltersForm').addEventListener('submit', async event => {
    event.preventDefault();
    await generateReport();
  });
  $('downloadParticipations').addEventListener('click', () =>
    download('/reports/export/participations.csv', 'queuesmart-participations.csv'));
  $('downloadServices').addEventListener('click', () =>
    download('/reports/export/services.csv', 'queuesmart-services.csv'));
  $('logoutBtn')?.addEventListener('click', () => {
    clearAccess(); localStorage.removeItem('currentUser');
    sessionStorage.removeItem('currentUser');
    window.location.replace('index.html');
  });
  loadServices().catch(error => message(error.message, true));
})();
