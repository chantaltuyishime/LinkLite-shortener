(() => {
  const copyText = async (value) => {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(value);
    const field = document.createElement('textarea');
    field.value = value;
    field.style.position = 'fixed';
    field.style.opacity = '0';
    document.body.appendChild(field);
    field.select();
    const copied = document.execCommand('copy');
    field.remove();
    if (!copied) throw new Error('Copy failed');
  };

  document.querySelectorAll('[data-copy]').forEach((button) => {
    button.addEventListener('click', async () => {
      const original = button.textContent.trim();
      const originalLabel = button.getAttribute('aria-label');
      try {
        await copyText(button.dataset.copy);
        button.textContent = 'Copied!';
        button.setAttribute('aria-label', 'Copied to clipboard');
      } catch (_) {
        button.textContent = 'Select link to copy';
      }
      window.setTimeout(() => {
        button.textContent = original;
        if (originalLabel) button.setAttribute('aria-label', originalLabel);
        else button.removeAttribute('aria-label');
      }, 1600);
    });
  });

  document.querySelectorAll('[data-password-toggle]').forEach((button) => {
    const input = document.getElementById(button.getAttribute('aria-controls'));
    if (!input) return;
    button.addEventListener('click', () => {
      const showPassword = input.type === 'password';
      input.type = showPassword ? 'text' : 'password';
      button.textContent = showPassword ? 'Hide password' : 'Show password';
      button.setAttribute('aria-pressed', String(showPassword));
    });
  });

  const successOverlay = document.getElementById('shorten-success');
  if (successOverlay) {
    const closeButton = successOverlay.querySelector('[data-close-modal]');
    const closeModal = () => successOverlay.remove();
    closeButton.addEventListener('click', closeModal);
    successOverlay.addEventListener('click', (event) => {
      if (event.target === successOverlay) closeModal();
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') closeModal();
    }, { once: true });
    closeButton.focus();
  }

  const source = document.getElementById('click-data');
  const chart = document.getElementById('click-chart');
  if (!source || !chart) return;
  let rows;
  try { rows = JSON.parse(source.textContent); } catch (_) { return; }
  if (!rows.length) return;
  rows = rows.slice(-14);
  const width = 760;
  const height = 240;
  const margin = { top: 15, right: 18, bottom: 35, left: 32 };
  const innerWidth = width - margin.left - margin.right;
  const innerHeight = height - margin.top - margin.bottom;
  const maxValue = Math.max(1, ...rows.map((row) => row.count));
  const x = (index) => margin.left + (rows.length === 1 ? innerWidth / 2 : (index / (rows.length - 1)) * innerWidth);
  const y = (value) => margin.top + innerHeight - (value / maxValue) * innerHeight;
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
  svg.setAttribute('preserveAspectRatio', 'none');
  svg.setAttribute('aria-hidden', 'true');

  const defs = document.createElementNS(svg.namespaceURI, 'defs');
  const gradient = document.createElementNS(svg.namespaceURI, 'linearGradient');
  gradient.setAttribute('id', 'chart-fill');
  gradient.setAttribute('x1', '0'); gradient.setAttribute('x2', '0');
  gradient.setAttribute('y1', '0'); gradient.setAttribute('y2', '1');
  [['0%', '#635bff', '.23'], ['100%', '#635bff', '0']].forEach(([offset, color, opacity]) => {
    const stop = document.createElementNS(svg.namespaceURI, 'stop');
    stop.setAttribute('offset', offset); stop.setAttribute('stop-color', color); stop.setAttribute('stop-opacity', opacity);
    gradient.appendChild(stop);
  });
  defs.appendChild(gradient); svg.appendChild(defs);

  for (let i = 0; i <= 3; i++) {
    const value = Math.round((maxValue * i) / 3);
    const yy = y(value);
    const line = document.createElementNS(svg.namespaceURI, 'line');
    line.setAttribute('x1', margin.left); line.setAttribute('x2', width - margin.right);
    line.setAttribute('y1', yy); line.setAttribute('y2', yy); line.setAttribute('class', 'grid-line'); svg.appendChild(line);
    const label = document.createElementNS(svg.namespaceURI, 'text');
    label.setAttribute('x', margin.left - 9); label.setAttribute('y', yy + 3); label.setAttribute('text-anchor', 'end');
    label.textContent = String(value); svg.appendChild(label);
  }
  const points = rows.map((row, index) => [x(index), y(row.count)]);
  const linePath = points.map(([px, py], index) => `${index ? 'L' : 'M'} ${px} ${py}`).join(' ');
  const area = document.createElementNS(svg.namespaceURI, 'path');
  area.setAttribute('d', `${linePath} L ${points[points.length - 1][0]} ${height - margin.bottom} L ${points[0][0]} ${height - margin.bottom} Z`);
  area.setAttribute('class', 'chart-area'); svg.appendChild(area);
  const path = document.createElementNS(svg.namespaceURI, 'path'); path.setAttribute('d', linePath); path.setAttribute('class', 'chart-line'); svg.appendChild(path);
  points.forEach(([px, py], index) => {
    const dot = document.createElementNS(svg.namespaceURI, 'circle'); dot.setAttribute('cx', px); dot.setAttribute('cy', py); dot.setAttribute('r', '4'); dot.setAttribute('class', 'chart-dot'); svg.appendChild(dot);
    if (rows.length <= 10 || index % Math.ceil(rows.length / 7) === 0 || index === rows.length - 1) {
      const label = document.createElementNS(svg.namespaceURI, 'text');
      label.setAttribute('x', px); label.setAttribute('y', height - 9); label.setAttribute('text-anchor', 'middle');
      label.textContent = new Date(`${rows[index].date}T00:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }); svg.appendChild(label);
    }
  });
  chart.appendChild(svg);
})();
