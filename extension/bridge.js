if (location.origin === "http://127.0.0.1:8000" && location.pathname === "/capture/") {
  chrome.runtime.onMessage.addListener((message, sender, reply) => {
    if (sender.id !== chrome.runtime.id || !["scope","catalog","save"].includes(message?.action)) return
    const nonce = crypto.randomUUID()
    const timer = setTimeout(() => {
      removeEventListener("message", receive)
      reply({ok:false,error:"CLEO Notes did not respond. Reload its capture tab and retry."})
    }, 11_000)
    function receive(event) {
      if (event.source !== window || event.origin !== location.origin ||
          event.data?.type !== "cleo-extension-answer" || event.data.nonce !== nonce) return
      removeEventListener("message",receive)
      clearTimeout(timer)
      reply(event.data)
    }
    addEventListener("message",receive)
    window.postMessage({...message,type:"cleo-extension-request",nonce},location.origin)
    return true
  })
}
