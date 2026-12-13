/*
TÁC GIẢ : PHẠM HỮU TIẾN
*/
import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import { initQWebChannel } from "./qwebchannel";

if (window.qt && window.qt.webChannelTransport) {
  initQWebChannel(window.qt.webChannelTransport, function (channel) {
    window.pyBridge = channel.objects.pyBridge;
    window.dispatchEvent(new CustomEvent("pyBridgeReady"));
  });
}

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
