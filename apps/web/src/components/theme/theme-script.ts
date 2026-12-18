export const THEME_KEY = "messaj_theme";

/**
 * Inline script for <head>: applies the saved theme before first paint (no flash).
 * Kept tiny and dependency-free on purpose.
 */
export const THEME_SCRIPT = `(function(){try{var p=localStorage.getItem("${THEME_KEY}");if(p!=="light"&&p!=="dark")p="system";var d=p==="dark"||(p==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);document.documentElement.dataset.theme=d?"dark":"light";}catch(e){}})()`;
