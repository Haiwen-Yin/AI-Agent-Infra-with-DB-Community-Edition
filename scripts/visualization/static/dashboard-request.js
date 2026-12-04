/* Use the Dashboard login proof for same-origin compatibility-page mutations. */
window.dashboardRequest = function (path, options) {
  var url = new URL(path, window.location.href);
  if (url.origin !== window.location.origin || !url.pathname.startsWith("/api/")) {
    throw new Error("Expected a local Dashboard API");
  }
  var init = Object.assign({}, options);
  if (!["GET", "HEAD", "OPTIONS"].includes((init.method || "GET").toUpperCase())) {
    var headers = new Headers(init.headers);
    var csrf = localStorage.getItem("cxDashboardCsrf");
    if (csrf) headers.set("X-CSRF-Token", csrf);
    init.headers = headers;
    init.redirect = "error";
  }
  return fetch(url, init);
};
