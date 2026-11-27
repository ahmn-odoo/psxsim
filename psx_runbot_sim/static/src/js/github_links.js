/** psx_runbot_sim: runbot pages link to https://github.com/<owner>/<repo>/...
 * The simulator has no GitHub: send those links to the simulated Git host
 * pages instead, so that a click during a demo never leaves the machine. */
(function () {
    const PATTERN = /^https?:\/\/github\.com\/([^/]+)\/([^/#?]+)(\/.*)?$/;
    function rewrite(href) {
        const m = PATTERN.exec(href);
        if (!m) {
            return null;
        }
        const repo = m[2].replace(/\.git$/, "");
        return `/sim/github/${m[1]}/${repo}${m[3] || ""}`;
    }
    document.addEventListener("click", (ev) => {
        const link = ev.target.closest && ev.target.closest("a[href^='https://github.com/'], a[href^='http://github.com/']");
        if (!link) {
            return;
        }
        const target = rewrite(link.getAttribute("href"));
        if (target) {
            ev.preventDefault();
            window.open(target, link.target || "_self");
        }
    }, true);
})();
