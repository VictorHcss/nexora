/*
 * Nexora WebChat loader.
 * <script src="https://<nexora>/widget.js" data-nexora-key="wc_..." async></script>
 * Adds a floating button that opens the chat in an iframe served by Nexora, so the host
 * site's CSS and JS never touch the chat (and vice versa).
 */
(function () {
  var script =
    document.currentScript || document.querySelector("script[data-nexora-key]");
  if (!script) return;
  var key = script.getAttribute("data-nexora-key");
  if (!key || window.__nexoraWidget) return;
  window.__nexoraWidget = true;
  var base = new URL(script.src, window.location.href).origin;
  var color = script.getAttribute("data-color") || "#3b54d9";

  var frame = document.createElement("iframe");
  frame.src = base + "/widget/" + encodeURIComponent(key);
  frame.title = "Chat de atendimento";
  frame.style.cssText =
    "position:fixed;bottom:92px;right:20px;width:370px;height:560px;max-width:calc(100vw - 40px);" +
    "max-height:calc(100vh - 120px);border:0;border-radius:16px;box-shadow:0 12px 40px rgba(0,0,0,.18);" +
    "z-index:2147483646;display:none;background:#fff;";

  var button = document.createElement("button");
  button.type = "button";
  button.setAttribute("aria-label", "Abrir chat de atendimento");
  button.style.cssText =
    "position:fixed;bottom:20px;right:20px;width:60px;height:60px;border-radius:50%;border:0;" +
    "cursor:pointer;z-index:2147483647;box-shadow:0 6px 20px rgba(0,0,0,.2);display:flex;" +
    "align-items:center;justify-content:center;background:" + color + ";";
  var chatIcon =
    '<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 ' +
    '0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>';
  var closeIcon =
    '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.5" ' +
    'stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>';
  button.innerHTML = chatIcon;

  var open = false;
  button.addEventListener("click", function () {
    open = !open;
    frame.style.display = open ? "block" : "none";
    button.innerHTML = open ? closeIcon : chatIcon;
    button.setAttribute("aria-label", open ? "Fechar chat" : "Abrir chat de atendimento");
  });

  function mount() {
    document.body.appendChild(frame);
    document.body.appendChild(button);
  }
  if (document.body) mount();
  else document.addEventListener("DOMContentLoaded", mount);
})();
