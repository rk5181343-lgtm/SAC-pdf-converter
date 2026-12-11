/* The password box needs one more request than the page does.

   In app.js, `loadPageGrid` asks for the page count without the password, while
   the thumbnails already send it. On a locked PDF the retry after "Use
   password" therefore failed with password_required again, which put the same
   box back on screen. The box then stayed there over a finished run, so a
   converted file looked like it had not converted.

   This file closes that gap and nothing else: the page-count request now goes
   out with the password, exactly like the thumbnails. Load it after app.js. */
(function () {
  var request = window.api;
  if (typeof request !== "function") return;

  window.api = function (path, options) {
    if (
      typeof path === "string" &&
      typeof window.passwordQuery === "function" &&
      /^\/api\/documents\/[^/]+\/pages$/.test(path)
    ) {
      path += window.passwordQuery();
    }
    return request.call(this, path, options);
  };
})();
