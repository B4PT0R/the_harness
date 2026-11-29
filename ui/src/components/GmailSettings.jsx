import React, { useEffect, useState } from "react";
import { useLocale } from "../i18n";
import { ResourceLink } from "./ResourceLink";

const path = "gmail/settings";

export function GmailSettings({ api, localUi }) {
  const { t } = useLocale();
  const [status, setStatus] = useState(null);
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    async function refresh() {
      try {
        const next = await api(path, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setStatus(next);
        if (next.flow !== "pending") setUrl("");
      } catch {
        if (!controller.signal.aborted) setError("gmailRequestError");
      }
    }
    refresh();
    window.addEventListener("focus", refresh);
    const timer = setInterval(() => { if (!document.hidden) refresh(); }, 3000);
    return () => {
      controller.abort();
      window.removeEventListener("focus", refresh);
      clearInterval(timer);
    };
  }, [api]);

  async function importClient(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || busy) return;
    setError("");
    setBusy(true);
    try {
      let web;
      try {
        if (file.size > 32_768) throw new Error();
        web = JSON.parse(await file.text()).web;
        if (![web?.client_id, web?.client_secret].every(value => typeof value === "string" && /^[\w.-]{1,512}$/.test(value))) throw new Error();
      } catch {
        setError("gmailInvalidFile");
        return;
      }
      await authorize({ client_id: web.client_id, client_secret: web.client_secret });
    } catch {
      setError("gmailRequestError");
    } finally { setBusy(false); }
  }

  async function authorize(body) {
    const result = await api(path, { method: "POST", body });
    const link = new URL(result.authorization_url);
    if (link.origin !== "https://accounts.google.com" || link.pathname !== "/o/oauth2/v2/auth") throw new Error();
    setStatus(value => ({ ...value, flow: "pending" }));
    setUrl(link.href);
  }

  async function enableSorting(event) {
    if (!event.nativeEvent.isTrusted || busy) return;
    setError("");
    setBusy(true);
    try { await authorize({ enable_sorting: true }); }
    catch { setError("gmailRequestError"); }
    finally { setBusy(false); }
  }

  async function disconnect() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      setStatus(await api(path, { method: "DELETE" }));
      setConfirm(false);
      setUrl("");
    } catch { setError("gmailRequestError"); }
    finally { setBusy(false); }
  }

  return <div className="gmail-settings">
    <p className="setting-help">{t("gmailSettingsHelp")}</p>
    <p role="status">{t(!status ? "gmailLoading" : status.email ? "gmailConnected" :
      status.mode === "managed" ? "gmailManaged" : status.mode === "unavailable" ? "gmailSetupUnavailable" : "gmailNotConnected",
    { email: status?.email })}</p>
    {status?.mode === "settings" && <>
      <details open={!status.email || undefined}>
        <summary>{t("gmailSetup")}</summary>
        <p className="setting-help">{t("gmailRedirectHelp")}</p>
        <label className="setting-field">{t("gmailRedirect")}
          <input value={status.redirect_uri} readOnly onFocus={event => event.target.select()} />
        </label>
        <label className="setting-field">{t("gmailImport")}
          <input type="file" accept=".json,application/json" disabled={busy || status.flow === "exchanging"} onChange={importClient} />
        </label>
      </details>
      {status.email && <p>{status.modify ? t("gmailSortingEnabled") :
        <button type="button" disabled={busy || ["pending", "exchanging"].includes(status.flow)} onClick={enableSorting}>{t("gmailEnableSorting")}</button>}</p>}
      {url && <p>{localUi ? <ResourceLink href={url}>{t("gmailAuthorize")}</ResourceLink> :
        <a href={url} target="_self" rel="noreferrer">{t("gmailAuthorize")}</a>}</p>}
      {["pending", "exchanging"].includes(status.flow) && <p className="setting-help">{t("gmailReturn")}</p>}
      {status.flow === "failed" && <p role="alert" className="error">{t("gmailConnectFailed")}</p>}
      {status.email && (confirm ? <div>
        <p className="setting-help">{t("gmailDisconnectHelp")}</p>
        <button type="button" disabled={busy} onClick={disconnect}>{t("gmailConfirmDisconnect")}</button>{" "}
        <button type="button" disabled={busy} onClick={() => setConfirm(false)}>{t("cancel")}</button>
      </div> : <button type="button" disabled={busy} onClick={() => setConfirm(true)}>{t("gmailDisconnect")}</button>)}
    </>}
    {error && <p role="alert" className="error">{t(error)}</p>}
  </div>;
}
