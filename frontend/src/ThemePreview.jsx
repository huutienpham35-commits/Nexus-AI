/*
TÁC GIẢ : PHẠM HỮU TIẾN
*/
function ThemePreview({ skin }) {
  const s = skin || {};
  const color = (name, fallback) => s[name] || fallback;
  const style = {
    "--nexus-app": color("app", "#fff"),
    "--nexus-panel": color("panel", "#f5f5f5"),
    "--nexus-card": color("card", "#fff"),
    "--nexus-raised": color("raised", color("card", "#fff")),
    "--nexus-inset": color("inset", color("panel", "#eee")),
    "--nexus-edge": color("hairline", "rgba(128,128,128,.25)"),
    "--nexus-ink": color("ink", "#111"),
    "--nexus-ink2": color("ink2", "rgba(128,128,128,.65)"),
    "--nexus-accent": color("accent", "#7967ff"),
    "--nexus-user": color("bubbleUser", color("accent", "#7967ff")),
  };
  return (
    <div data-skin-preview="" data-look="app" className="nexus-app" style={style}>
      <div className="nexus-window">
        <nav className="nexus-places" aria-hidden="true">
          <span className="nexus-place-brand" /><span /><span /><span /><i />
        </nav>
        <aside data-look="sidebar" data-sidebar-root="" data-sidebar className="nexus-sidebar">
          <div data-sidebar-top-row="true" className="nexus-sidebar-top">
            <span className="nexus-workspace" /><span className="nexus-search" /><span className="nexus-add" />
          </div>
          <div className="nexus-sidebar-title"><b /><i /></div>
          <div data-sidebar-bot-row="" className="nexus-bot active"><span /><em><b /><i /></em><small /></div>
          <div data-sidebar-bot-row="" className="nexus-bot"><span /><em><b /><i /></em></div>
          <div data-sidebar-bot-row="" className="nexus-bot"><span /><em><b /><i /></em></div>
          <div data-sidebar-bot-row="" className="nexus-bot"><span /><em><b /><i /></em></div>
          <div className="nexus-sidebar-foot"><span /><b /><i /></div>
        </aside>
        <main data-look="chat" className="nexus-chat">
          <div data-look="chat-header" className="nexus-chat-header">
            <div data-chathead-row className="nexus-chathead-row">
              <div data-chathead-identity className="nexus-chathead-identity"><span /><b /></div>
              <div className="nexus-chat-actions"><i /><i /></div>
            </div>
          </div>
          <div role="log" className="nexus-transcript">
            <div data-look="message-bot" className="nexus-message bot"><span /><div><b /><i /><i /></div></div>
            <div data-look="message-user" className="nexus-message user"><div><b /><i /></div></div>
            <div data-look="message-bot" className="nexus-message bot second"><span /><div><b /><i /></div></div>
          </div>
          <div data-look="composer" className="nexus-composer"><span /><div><b /><i /></div><button aria-hidden="true" /></div>
        </main>
      </div>
    </div>
  );
}
