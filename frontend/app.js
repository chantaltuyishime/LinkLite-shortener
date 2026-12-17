(() => {
  const root = document.getElementById("app");
  const config = window.LINKLITE_CONFIG;
  const tokenKey = "linklite.accessToken";
  const refreshKey = "linklite.refreshToken";
  const rememberKey = "linklite.remember";
  const state = { user: null, shortBase: "", notice: "" };

  class ApiError extends Error {
    constructor(message, statusCode) {
      super(message);
      this.status = statusCode;
    }
  }

  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);

  const getStoredValue = (key) => {
    try {
      return window.localStorage.getItem(key) || window.sessionStorage.getItem(key);
    } catch {
      return window.sessionStorage.getItem(key);
    }
  };

  const getAccessToken = () => getStoredValue(tokenKey);
  const getRefreshToken = () => getStoredValue(refreshKey);

  const clearSession = () => {
    [window.localStorage, window.sessionStorage].forEach((storage) => {
      try {
        storage.removeItem(tokenKey);
        storage.removeItem(refreshKey);
        storage.removeItem(rememberKey);
      } catch {
        if (storage === window.sessionStorage) throw new Error("Could not clear the LinkLite sign-in session.");
      }
    });
  };

  const saveSession = (payload, remember) => {
    const storage = remember ? window.localStorage : window.sessionStorage;
    try {
      clearSession();
      if (!payload.access_token) return;
      storage.setItem(tokenKey, payload.access_token);
      if (payload.refresh_token) storage.setItem(refreshKey, payload.refresh_token);
      storage.setItem(rememberKey, remember ? "1" : "0");
    } catch (error) {
      clearSession();
      throw new Error(`Could not save your sign-in session: ${error.message}`);
    }
  };

  const apiUrl = (path) => `${config.apiBaseUrl}${path}`;

  const getCsrfToken = async () => {
    const response = await fetch(apiUrl("/api/csrf/"), { credentials: "include" });
    if (!response.ok) throw new ApiError("Could not start a secure request. Please try again.", response.status);
    return (await response.json()).csrfToken;
  };

  const refreshAccessToken = async () => {
    const refreshToken = getRefreshToken();
    if (!refreshToken) return false;
    const csrfToken = await getCsrfToken();
    const response = await fetch(apiUrl("/api/auth/refresh/"), {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken,
      },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!response.ok) {
      clearSession();
      return false;
    }
    const payload = await response.json();
    saveSession(payload, getStoredValue(rememberKey) === "1");
    return Boolean(payload.access_token);
  };

  const responseError = (payload, statusCode) => {
    let message = payload?.detail || payload?.message || "The request could not be completed.";
    if (typeof message !== "string") {
      message = Object.values(message).flat().join(" ");
    }
    return new ApiError(message, statusCode);
  };

  const apiFetch = async (path, options = {}, canRefresh = true) => {
    const method = options.method || "GET";
    const headers = { Accept: "application/json" };
    const token = getAccessToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    if (options.body !== undefined) headers["Content-Type"] = "application/json";
    if (method !== "GET" && !token) headers["X-CSRFToken"] = await getCsrfToken();

    const response = await fetch(apiUrl(path), {
      method,
      credentials: "include",
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });

    if (response.status === 401 && token && canRefresh && await refreshAccessToken()) {
      return apiFetch(path, options, false);
    }
    if (response.status === 204) return null;

    let payload;
    try {
      payload = await response.json();
    } catch {
      throw new ApiError("The API returned an unreadable response.", response.status);
    }
    if (!response.ok) {
      if (response.status === 401 && token) clearSession();
      throw responseError(payload, response.status);
    }
    return payload;
  };

  const safeHttpUrl = (value) => {
    try {
      const url = new URL(value);
      return ["http:", "https:"].includes(url.protocol) ? url.href : "#";
    } catch {
      return "#";
    }
  };

  const shortUrl = (code) => `${state.shortBase}/${encodeURIComponent(code)}`;

  const linkHeader = (user, currentPath) => {
    if (user) {
      const label = user.username || user.email || "Account";
      return `<header class="topbar">
        <a class="brand" href="/" data-nav aria-label="LinkLite home"><span class="brand-icon">↗</span><span>LinkLite</span></a>
        <div class="account"><span class="avatar" aria-hidden="true">${escapeHtml(label.slice(0, 1).toUpperCase())}</span><span class="account-name">${escapeHtml(label)}</span><button class="logout-link" type="button" data-action="logout">Log out</button></div>
      </header>`;
    }
    const homeLinks = currentPath === "/" ? '<a href="#features">Features</a><a href="#about">About</a>' : "";
    return `<header class="topbar">
      <a class="brand" href="/" data-nav aria-label="LinkLite home"><span class="brand-icon">↗</span><span>LinkLite</span></a>
      <nav class="main-nav guest-nav" aria-label="Main navigation">
        ${homeLinks}
        <a href="/login/" data-nav>Log in</a>
        <a class="button button-primary" href="/register/" data-nav>Sign up</a>
      </nav>
    </header>`;
  };

  const sidebar = (active) => `<aside class="sidebar" aria-label="Workspace navigation">
    <p class="sidebar-label">WORKSPACE</p>
    <nav class="sidebar-nav">
      <a href="/dashboard/" data-nav class="${active === "dashboard" ? "active" : ""}"><span aria-hidden="true">▦</span> Overview</a>
      <a href="/dashboard/#links" data-nav class="${active === "links" ? "active" : ""}"><span aria-hidden="true">↗</span> My links</a>
      <a href="/links/new/" data-nav class="${active === "create" ? "active" : ""}"><span aria-hidden="true">＋</span> Create link</a>
      <a href="/" data-nav class="${active === "home" ? "active" : ""}"><span aria-hidden="true">⌁</span> Quick shorten</a>
    </nav>
    <div class="sidebar-note"><span class="sidebar-note-icon" aria-hidden="true">✦</span><strong>Make every link count.</strong><p>Simple short links, with the insights to match.</p></div>
  </aside>`;

  const footer = (home = false) => home
    ? `<footer class="home-footer"><div class="home-footer-inner">
        <a class="brand" href="/" data-nav><span class="brand-icon">↗</span><span>LinkLite</span></a>
        <p>Short links, clear insights.</p>
        <nav aria-label="Footer navigation"><a href="/" data-nav>Home</a><a href="#features">Features</a><a href="/login/" data-nav>Log in</a><a href="/register/" data-nav>Sign up</a></nav>
        <small>© 2026 LinkLite. All rights reserved.</small>
      </div></footer>`
    : '<footer class="site-footer">LinkLite <span>·</span> Short links, clear insights.</footer>';

  const layout = (content, user, currentPath, active = "") => {
    const isWorkspace = Boolean(user);
    document.body.classList.toggle("workspace-body", isWorkspace);
    const main = `<main class="page-shell${isWorkspace ? " workspace-content" : ""}" id="main-content">
      ${state.notice ? `<div class="notice" role="status">${escapeHtml(state.notice)}</div>` : ""}
      ${content}
    </main>`;
    state.notice = "";
    if (isWorkspace) {
      return `${linkHeader(user, currentPath)}<div class="app-layout">${sidebar(active)}${main}</div>${footer()}`;
    }
    return `${linkHeader(null, currentPath)}${main}${footer(currentPath === "/")}`;
  };

  const homePage = (user) => `<section class="landing-hero" id="home">
    <p class="eyebrow">LINKS MADE LIGHTER</p>
    <h1>Make your links<br><span>work harder.</span></h1>
    <p class="landing-copy">Shorten, share, and track your URLs with links that are easy to remember.</p>
    <form class="shorten-card" id="shorten-form" data-form="shorten">
      <p class="form-error" id="shorten-error" role="alert" hidden></p>
      <label class="shorten-label" for="landing-url">Paste your long URL</label>
      <div class="landing-input-row"><span class="url-symbol" aria-hidden="true">↗</span><input id="landing-url" type="url" name="target_url" placeholder="Paste your long URL" required><button class="button button-primary landing-submit" type="submit">Shorten link <span aria-hidden="true">→</span></button></div>
      <details class="custom-code"><summary>Optional: customize your short link</summary><label class="sr-only" for="landing-code">Custom short code</label><div class="code-input"><span>${escapeHtml(state.shortBase)}/</span><input id="landing-code" type="text" name="code" placeholder="your-custom-code" minlength="3" maxlength="30" pattern="[A-Za-z0-9_-]{3,30}"></div><p class="field-help">3–30 letters, numbers, hyphens, or underscores.</p></details>
    </form>
    <div class="landing-points"><span><i>✓</i> Free to use</span><span><i>✓</i> Simple sharing</span><span><i>✓</i> Track clicks</span></div>
  </section>
  <a class="scroll-cue" href="#features"><span aria-hidden="true">↓</span> Scroll to explore</a>
  <section class="landing-section" id="features"><div class="landing-section-heading"><p class="eyebrow">LINKLITE FEATURES</p><h2>Everything you need for better links</h2><p>Simple tools to manage and understand your links.</p></div>
    <div class="feature-row" aria-label="LinkLite features"><article class="feature-card"><span class="feature-icon">↗</span><h2>Short &amp; shareable</h2><p>Turn long URLs into clean, short links that fit anywhere.</p></article><article class="feature-card"><span class="feature-icon feature-icon-blue">▥</span><h2>Know what works</h2><p>Track clicks and understand how people interact with your links.</p></article><article class="feature-card"><span class="feature-icon feature-icon-purple">✦</span><h2>Make it yours</h2><p>Choose custom short codes that people can remember.</p></article></div>
  </section>
  <section class="landing-section how-section" id="about"><div class="landing-section-heading"><p class="eyebrow">THREE SIMPLE STEPS</p><h2>How LinkLite works</h2></div><div class="steps-grid"><article><span>01</span><h3>Paste your URL</h3><p>Enter the long link you want to shorten.</p></article><article><span>02</span><h3>Create your short link</h3><p>LinkLite creates a shorter, shareable URL.</p></article><article><span>03</span><h3>Share and track</h3><p>Share your link and view its click statistics.</p></article></div></section>
  <section class="landing-cta"><p class="eyebrow">READY WHEN YOU ARE</p><h2>Ready to make your links lighter?</h2><p>Start shortening your links with LinkLite today.</p><a class="button button-primary" href="#shorten-form">Get started for free <span aria-hidden="true">→</span></a></section>
  <div id="shorten-result"></div>`;

  const authPage = (register) => {
    const title = register ? "Create your account" : "Welcome back";
    const intro = register
      ? "Start shortening and tracking your links."
      : "Sign in to manage your short links and see how they perform.";
    return `<section class="auth-page" aria-labelledby="auth-title"><div class="auth-card">
      <div class="auth-form"><p class="eyebrow">YOUR LINKLITE WORKSPACE</p><h1 id="auth-title">${title}</h1><p class="auth-intro">${intro}</p>
        <p class="form-error" id="auth-error" role="alert" hidden></p><p class="notice" id="auth-success" role="status" hidden></p>
        <form data-form="${register ? "register" : "login"}">
          <div class="auth-field"><label for="email">Email address</label><input id="email" name="email" type="email" placeholder="you@example.com" autocomplete="${register ? "email" : "username"}" required autofocus></div>
          <div class="auth-field"><label for="password">Password</label><input id="password" name="password" type="password" placeholder="${register ? "At least 8 characters" : "Enter your password"}" minlength="${register ? "8" : "1"}" autocomplete="${register ? "new-password" : "current-password"}" required><button class="password-toggle" type="button" data-password-toggle aria-controls="password" aria-pressed="false">Show password</button></div>
          ${register ? '<div class="auth-field"><label for="confirm-password">Confirm password</label><input id="confirm-password" name="confirm_password" type="password" placeholder="Enter your password again" minlength="8" autocomplete="new-password" required><button class="password-toggle" type="button" data-password-toggle aria-controls="confirm-password" aria-pressed="false">Show password</button></div>' : '<div class="remember-row"><input id="remember-me" name="remember_me" type="checkbox" value="1"><label for="remember-me">Remember me for 2 weeks</label></div>'}
          <button class="button button-primary auth-submit" type="submit">${register ? "Create account" : "Sign in"} <span aria-hidden="true">→</span></button>
        </form>
        <p class="auth-signup">${register ? 'Already have an account? <a href="/login/" data-nav>Sign in</a>' : 'New to LinkLite? <a href="/register/" data-nav>Create an account</a>'}</p>
      </div>
      <aside class="auth-aside" aria-label="About LinkLite"><span class="auth-aside-icon" aria-hidden="true">↗</span><p class="eyebrow">SHORT LINKS, CLEAR INSIGHTS</p><h2>Make every link count.</h2><p>Keep your links organized, share them with confidence, and understand what gets clicked.</p><div class="auth-link-preview" aria-hidden="true"><span class="auth-link-symbol">↗</span><span class="auth-link-line"><i></i><i></i><i></i></span><span class="auth-link-check">✓</span></div><div class="auth-benefits"><span>Simple to manage</span><span>Made to share</span></div></aside>
    </div></section>`;
  };

  const dashboardPage = async () => {
    const query = new URLSearchParams(window.location.search);
    const params = new URLSearchParams();
    ["q", "sort", "page"].forEach((key) => {
      if (query.has(key)) params.set(key, query.get(key));
    });
    const queryString = params.toString();
    const result = await apiFetch(`/api/dashboard/${queryString ? `?${queryString}` : ""}`);
    const rows = result.results.map((link) => `<tr>
      <td><a class="short-code" href="/links/${link.id}/" data-nav>/${escapeHtml(link.code)}</a><button class="copy-icon" type="button" data-copy="${escapeHtml(link.short_url)}" aria-label="Copy short link" title="Copy short link">▢</button></td>
      <td><a class="destination" href="${escapeHtml(safeHttpUrl(link.target_url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(link.target_url)}</a></td>
      <td><span class="click-pill">${Number(link.total_clicks) || 0}</span></td>
      <td class="date-cell">${escapeHtml(new Date(link.created_at).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }))}</td>
      <td><a class="row-link" href="/links/${link.id}/" data-nav aria-label="View details">↗</a></td>
    </tr>`).join("");
    const sort = query.get("sort") || "newest";
    const search = query.get("q") || "";
    const pagination = result.num_pages > 1 ? `<nav class="pagination" aria-label="Pagination">
      <span>Page ${result.page} of ${result.num_pages}</span><div>
      ${result.has_previous ? `<a class="button button-light" href="/dashboard/?${new URLSearchParams({ q: search, sort, page: String(result.page - 1) })}" data-nav>Previous</a>` : ""}
      ${result.has_next ? `<a class="button button-light" href="/dashboard/?${new URLSearchParams({ q: search, sort, page: String(result.page + 1) })}" data-nav>Next</a>` : ""}
      </div></nav>` : "";
    const table = result.count
      ? `<div class="table-wrap"><table><thead><tr><th>SHORT LINK</th><th>DESTINATION</th><th>CLICKS</th><th>CREATED</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>${pagination}`
      : `<div class="empty-state"><div class="empty-icon">↗</div><h3>${search ? "No matching links" : "Your first short link is waiting"}</h3><p>${search ? "Try another search or clear the search field." : "Turn a long URL into a link that's easy to share and track."}</p>${search ? "" : '<a class="button button-primary" href="/links/new/" data-nav>Create your first link</a>'}</div>`;
    return `<section class="welcome-row"><div><p class="eyebrow">YOUR WORKSPACE</p><h1>Your links, at a glance</h1><p class="subheading">Create, organize, and track your short links.</p></div><a class="button button-primary" href="/links/new/" data-nav><span aria-hidden="true">＋</span> Create link</a></section>
      <section class="stats-grid" aria-label="Link statistics"><article class="stat-card"><span class="stat-icon">↗</span><div><p>Total links</p><strong>${result.total_links}</strong></div></article><article class="stat-card"><span class="stat-icon stat-icon-soft">◎</span><div><p>Total clicks</p><strong>${result.total_clicks}</strong></div></article><article class="stat-card"><span class="stat-icon stat-icon-blue">⌁</span><div><p>Showing</p><strong>${result.count}</strong><small>matching links</small></div></article></section>
      <section class="panel links-panel" id="links"><div class="panel-heading"><div><h2>All links</h2><p>Your shortened URLs and their performance.</p></div></div>
        <form class="toolbar" data-form="filter"><label class="search-box"><span aria-hidden="true">⌕</span><input type="search" name="q" value="${escapeHtml(search)}" placeholder="Search links or destinations" aria-label="Search links"></label>
          <label class="sort-control">Sort by <select name="sort"><option value="newest" ${sort === "newest" ? "selected" : ""}>Newest</option><option value="oldest" ${sort === "oldest" ? "selected" : ""}>Oldest</option><option value="clicks" ${sort === "clicks" ? "selected" : ""}>Most clicks</option><option value="code" ${sort === "code" ? "selected" : ""}>Code</option></select></label><button class="button button-light" type="submit">Search</button>
        </form>${table}
      </section>`;
  };

  const createLinkPage = () => `<div class="breadcrumbs"><a href="/dashboard/" data-nav>My links</a><span>/</span><span>Create link</span></div>
    <section class="form-page"><div class="form-heading"><span class="eyebrow">NEW SHORT LINK</span><h1>Make a long URL easier to share</h1><p>Paste a destination, then choose a custom code or let LinkLite make one for you.</p></div>
      <div class="create-layout"><div class="panel form-panel"><div class="form-error" id="create-error" role="alert" hidden></div>
        <form data-form="create"><label for="target-url">Destination URL</label><input id="target-url" type="url" name="target_url" placeholder="https://example.com/a/very/long/page" required autofocus><p class="field-help">The page visitors will reach after opening your short link.</p>
          <label for="short-code">Custom code <span class="optional">Optional</span></label><div class="code-input"><span>${escapeHtml(state.shortBase)}/</span><input id="short-code" type="text" name="code" placeholder="e.g. summer-sale" minlength="3" maxlength="30" pattern="[A-Za-z0-9_-]{3,30}" aria-describedby="code-help"></div><p id="code-help" class="field-help">3–30 letters, numbers, hyphens, or underscores. Leave blank for a random code.</p>
          <div class="form-actions"><a class="button button-light" href="/dashboard/" data-nav>Cancel</a><button class="button button-primary" type="submit">Create short link <span aria-hidden="true">→</span></button></div>
        </form>
      </div><aside class="panel create-help"><span class="help-icon" aria-hidden="true">✦</span><h2>A few helpful tips</h2><p>Make links easier to recognize and share.</p><ul><li>Use a short, descriptive custom code.</li><li>Check the destination before sharing.</li><li>Review clicks anytime from your dashboard.</li></ul><a href="/dashboard/" data-nav>View your dashboard <span aria-hidden="true">→</span></a></aside></div>
    </section>`;

  const chart = (rows) => {
    const container = document.getElementById("click-chart");
    if (!container || !rows.length) return;
    const values = rows.slice(-14);
    const width = 760;
    const height = 240;
    const margin = { top: 15, right: 18, bottom: 35, left: 32 };
    const innerWidth = width - margin.left - margin.right;
    const innerHeight = height - margin.top - margin.bottom;
    const maxValue = Math.max(1, ...values.map((row) => row.count));
    const x = (index) => margin.left + (values.length === 1 ? innerWidth / 2 : (index / (values.length - 1)) * innerWidth);
    const y = (value) => margin.top + innerHeight - (value / maxValue) * innerHeight;
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");

    const defs = document.createElementNS(svg.namespaceURI, "defs");
    const gradient = document.createElementNS(svg.namespaceURI, "linearGradient");
    gradient.setAttribute("id", "chart-fill");
    gradient.setAttribute("x1", "0");
    gradient.setAttribute("x2", "0");
    gradient.setAttribute("y1", "0");
    gradient.setAttribute("y2", "1");
    [["0%", "#635bff", ".23"], ["100%", "#635bff", "0"]].forEach(([offset, color, opacity]) => {
      const stop = document.createElementNS(svg.namespaceURI, "stop");
      stop.setAttribute("offset", offset);
      stop.setAttribute("stop-color", color);
      stop.setAttribute("stop-opacity", opacity);
      gradient.appendChild(stop);
    });
    defs.appendChild(gradient);
    svg.appendChild(defs);

    for (let index = 0; index <= 3; index += 1) {
      const value = Math.round((maxValue * index) / 3);
      const yPosition = y(value);
      const line = document.createElementNS(svg.namespaceURI, "line");
      line.setAttribute("x1", margin.left);
      line.setAttribute("x2", width - margin.right);
      line.setAttribute("y1", yPosition);
      line.setAttribute("y2", yPosition);
      line.setAttribute("class", "grid-line");
      svg.appendChild(line);
      const label = document.createElementNS(svg.namespaceURI, "text");
      label.setAttribute("x", margin.left - 9);
      label.setAttribute("y", yPosition + 3);
      label.setAttribute("text-anchor", "end");
      label.textContent = String(value);
      svg.appendChild(label);
    }

    const points = values.map((row, index) => [x(index), y(row.count)]);
    const linePath = points.map(([pointX, pointY], index) => `${index ? "L" : "M"} ${pointX} ${pointY}`).join(" ");
    const area = document.createElementNS(svg.namespaceURI, "path");
    area.setAttribute("d", `${linePath} L ${points[points.length - 1][0]} ${height - margin.bottom} L ${points[0][0]} ${height - margin.bottom} Z`);
    area.setAttribute("class", "chart-area");
    svg.appendChild(area);
    const line = document.createElementNS(svg.namespaceURI, "path");
    line.setAttribute("d", linePath);
    line.setAttribute("class", "chart-line");
    svg.appendChild(line);
    points.forEach(([pointX, pointY], index) => {
      const dot = document.createElementNS(svg.namespaceURI, "circle");
      dot.setAttribute("cx", pointX);
      dot.setAttribute("cy", pointY);
      dot.setAttribute("r", "4");
      dot.setAttribute("class", "chart-dot");
      svg.appendChild(dot);
      if (values.length <= 10 || index % Math.ceil(values.length / 7) === 0 || index === values.length - 1) {
        const label = document.createElementNS(svg.namespaceURI, "text");
        label.setAttribute("x", pointX);
        label.setAttribute("y", height - 9);
        label.setAttribute("text-anchor", "middle");
        label.textContent = new Date(`${values[index].date}T00:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric" });
        svg.appendChild(label);
      }
    });
    container.appendChild(svg);
  };

  const detailPage = async (id) => {
    const [link, analytics] = await Promise.all([
      apiFetch(`/api/links/${encodeURIComponent(id)}/`),
      apiFetch(`/api/links/${encodeURIComponent(id)}/analytics/`),
    ]);
    state.daily = analytics.daily || [];
    const shareUrl = shortUrl(link.code);
    const daily = state.daily;
    const chartSection = daily.length
      ? '<div class="chart"><div id="click-chart" role="img" aria-label="Chart of daily link clicks"></div></div>'
      : '<div class="chart-empty"><div class="empty-icon">⌁</div><h3>No clicks yet</h3><p>Your daily activity will appear here once someone opens this link.</p></div>';
    return `<div class="breadcrumbs"><a href="/dashboard/" data-nav>My links</a><span>/</span><span>Link details</span></div>
      <section class="welcome-row detail-welcome"><div><p class="eyebrow">LINK ANALYTICS</p><h1>/${escapeHtml(link.code)}</h1><p class="subheading">Created ${escapeHtml(new Date(link.created_at).toLocaleDateString(undefined, { month: "long", day: "numeric", year: "numeric" }))}</p></div><a class="button button-light" href="/dashboard/" data-nav>← Back to links</a></section>
      <section class="detail-grid"><article class="panel link-summary"><div class="panel-heading"><div><h2>Your short link</h2><p>Share this address anywhere.</p></div></div><div class="share-link"><a href="${escapeHtml(shareUrl)}" target="_blank" rel="noopener noreferrer">${escapeHtml(shareUrl)}</a><button class="button button-primary" type="button" data-copy="${escapeHtml(shareUrl)}">Copy link</button></div><div class="destination-block"><span class="eyebrow">DESTINATION</span><a href="${escapeHtml(safeHttpUrl(link.target_url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(link.target_url)}</a></div></article>
        <article class="stat-card detail-stat"><span class="stat-icon stat-icon-soft">◎</span><div><p>Total clicks</p><strong>${analytics.total_clicks}</strong><small>All time</small></div></article>
      </section>
      <section class="panel chart-panel"><div class="panel-heading"><div><h2>Clicks over time</h2><p>Daily visits to this short link.</p></div><span class="period-tag">All time</span></div>${chartSection}</section>`;
  };

  const normalizePath = () => {
    const path = window.location.pathname;
    return path.length > 1 ? path.replace(/\/+$/, "") : path;
  };

  const render = async () => {
    const path = normalizePath();
    if (!config?.apiBaseUrl) {
      root.innerHTML = `<main class="page-shell" id="main-content"><div class="form-error" role="alert">The frontend build is missing LINKLITE_API_BASE_URL. Set it in Vercel and redeploy.</div></main>`;
      return;
    }
    root.innerHTML = '<main class="page-shell" id="main-content"><p role="status">Loading LinkLite...</p></main>';
    let user = null;
    try {
      const response = await apiFetch("/api/auth/me/");
      user = response.user;
    } catch (error) {
      if (!(error instanceof ApiError) || ![401, 403].includes(error.status)) {
        root.innerHTML = `<main class="page-shell" id="main-content"><div class="form-error" role="alert">${escapeHtml(error.message)} Check that the Render API is available and allows this Vercel origin.</div></main>`;
        return;
      }
    }

    const privateRoute = path === "/dashboard" || path === "/links/new" || /^\/links\/\d+$/.test(path);
    if (privateRoute && !user) {
      window.history.replaceState({}, "", `/login/?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);
      return render();
    }
    if (user && (path === "/login" || path === "/register")) {
      window.history.replaceState({}, "", "/dashboard/");
      return render();
    }

    let content;
    let active = "";
    try {
      if (path === "/") {
        content = homePage(user);
        active = "home";
      } else if (path === "/login") {
        content = authPage(false);
      } else if (path === "/register") {
        content = authPage(true);
      } else if (path === "/dashboard") {
        content = await dashboardPage();
        active = "dashboard";
      } else if (path === "/links/new") {
        content = createLinkPage();
        active = "create";
      } else if (/^\/links\/\d+$/.test(path)) {
        content = await detailPage(path.split("/").pop());
        active = "links";
      } else {
        content = '<section class="empty-state"><div class="empty-icon">↗</div><h3>Page not found</h3><p>That LinkLite page does not exist.</p><a class="button button-primary" href="/" data-nav>Go home</a></section>';
      }
      root.innerHTML = layout(content, user, path, active);
      if (path === "/") document.title = "LinkLite | Shorten, share, track";
      else if (path === "/login") document.title = "Sign in | LinkLite";
      else if (path === "/register") document.title = "Create account | LinkLite";
      else document.title = `${path === "/dashboard" ? "My links" : "Link details"} | LinkLite`;
      if (/^\/links\/\d+$/.test(path)) chart(state.daily || []);
    } catch (error) {
      root.innerHTML = layout(`<div class="form-error" role="alert">${escapeHtml(error.message)}</div>`, user, path, active);
    }
  };

  const navigate = (path, replace = false) => {
    if (replace) window.history.replaceState({}, "", path);
    else window.history.pushState({}, "", path);
    if (!path.includes("#")) window.scrollTo(0, 0);
    render();
  };

  const showError = (id, message) => {
    const element = document.getElementById(id);
    if (!element) return;
    element.textContent = message;
    element.hidden = false;
  };

  const showSuccess = (id, message) => {
    const element = document.getElementById(id);
    if (!element) return;
    element.textContent = message;
    element.hidden = false;
  };

  const copyText = async (value) => {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(value);
    const field = document.createElement("textarea");
    field.value = value;
    field.style.position = "fixed";
    field.style.opacity = "0";
    document.body.appendChild(field);
    field.select();
    const copied = document.execCommand("copy");
    field.remove();
    if (!copied) throw new Error("Copy failed");
  };

  const showShortResult = (result) => {
    const host = document.getElementById("shorten-result");
    if (!host) return;
    host.innerHTML = `<div class="success-overlay" id="shorten-success" role="presentation"><section class="success-modal" role="dialog" aria-modal="true" aria-labelledby="success-title" aria-describedby="success-description"><header class="success-modal-header"><span class="success-check" aria-hidden="true">✓</span><h2 id="success-title">Link shortened!</h2><button class="modal-close" type="button" aria-label="Close dialog" data-action="close-modal">×</button></header><div class="success-modal-body"><div class="short-result"><span id="success-description">Your shortened link:</span><a href="${escapeHtml(result.short_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(result.short_url)}</a></div><button class="button button-primary copy-result" type="button" data-copy="${escapeHtml(result.short_url)}">▢ <span>Copy link</span></button><p class="destination-note">Goes to <a href="${escapeHtml(safeHttpUrl(result.target_url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(result.target_url)}</a></p></div></section></div>`;
    host.querySelector(".modal-close").focus();
  };

  document.addEventListener("click", async (event) => {
    const link = event.target.closest("a[data-nav]");
    if (link && link.origin === window.location.origin) {
      event.preventDefault();
      navigate(`${link.pathname}${link.search}${link.hash}`);
      return;
    }

    const action = event.target.closest("[data-action]");
    if (action?.dataset.action === "close-modal") {
      document.getElementById("shorten-success")?.remove();
    } else if (action?.dataset.action === "logout") {
      try {
        await apiFetch("/api/auth/logout/", { method: "POST" });
      } catch (error) {
        state.notice = `Signed out locally. ${error.message}`;
      } finally {
        clearSession();
        navigate("/", true);
      }
    }

    const copyButton = event.target.closest("[data-copy]");
    if (copyButton) {
      const original = copyButton.textContent.trim();
      try {
        await copyText(copyButton.dataset.copy);
        copyButton.textContent = "Copied!";
      } catch {
        copyButton.textContent = "Copy failed";
      }
      window.setTimeout(() => { copyButton.textContent = original; }, 1600);
    }

    const passwordButton = event.target.closest("[data-password-toggle]");
    if (passwordButton) {
      const input = document.getElementById(passwordButton.getAttribute("aria-controls"));
      if (!input) return;
      const showPassword = input.type === "password";
      input.type = showPassword ? "text" : "password";
      passwordButton.textContent = showPassword ? "Hide password" : "Show password";
      passwordButton.setAttribute("aria-pressed", String(showPassword));
    }
  });

  document.addEventListener("submit", async (event) => {
    const form = event.target;
    const formType = form.dataset.form;
    if (!formType) return;
    event.preventDefault();
    const values = Object.fromEntries(new FormData(form).entries());
    const submitButton = form.querySelector('button[type="submit"]');
    if (submitButton) submitButton.disabled = true;

    try {
      if (formType === "shorten") {
        const result = await apiFetch("/api/shorten/", {
          method: "POST",
          body: { target_url: values.target_url, code: values.code || "" },
        });
        showShortResult(result);
      } else if (formType === "login") {
        const result = await apiFetch("/api/auth/login/", {
          method: "POST",
          body: {
            email: values.email,
            password: values.password,
            remember_me: values.remember_me === "1",
          },
        });
        saveSession(result, values.remember_me === "1");
        navigate("/dashboard/");
      } else if (formType === "register") {
        const result = await apiFetch("/api/auth/register/", {
          method: "POST",
          body: {
            email: values.email,
            password: values.password,
            confirm_password: values.confirm_password,
          },
        });
        if (result.needs_confirmation) {
          showSuccess("auth-success", result.message);
        } else {
          saveSession(result, false);
          navigate("/dashboard/");
        }
      } else if (formType === "create") {
        const result = await apiFetch("/api/shorten/", {
          method: "POST",
          body: { target_url: values.target_url, code: values.code || "" },
        });
        navigate(`/links/${result.id}/`);
      } else if (formType === "filter") {
        const params = new URLSearchParams();
        if (values.q) params.set("q", values.q);
        if (values.sort) params.set("sort", values.sort);
        const queryString = params.toString();
        navigate(`/dashboard/${queryString ? `?${queryString}` : ""}`);
      }
    } catch (error) {
      const errorId = formType === "shorten" ? "shorten-error" : formType === "create" ? "create-error" : "auth-error";
      showError(errorId, error.message);
    } finally {
      if (submitButton?.isConnected) submitButton.disabled = false;
    }
  });

  document.addEventListener("change", (event) => {
    if (event.target.matches('.toolbar select[name="sort"]')) {
      event.target.form.requestSubmit();
    }
  });

  window.addEventListener("popstate", render);

  const loadConfig = async () => {
    if (!config?.apiBaseUrl) return;
    const result = await apiFetch("/api/config/");
    state.shortBase = result.short_base.replace(/\/+$/, "");
  };

  loadConfig().then(render).catch((error) => {
    root.innerHTML = `<main class="page-shell" id="main-content"><div class="form-error" role="alert">${escapeHtml(error.message)} Check the API URL and backend CORS configuration.</div></main>`;
  });
})();
