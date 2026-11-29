import React, { useContext, useEffect, useState } from "react";
import { ResourceRequest } from "./ResourceLink";
import { useLocale } from "../i18n";

export function GmailApproval({ payload }) {
  const request = useContext(ResourceRequest);
  const { t } = useLocale();
  const [review, setReview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const id = payload.id;
  const path = typeof id === "string" && /^[a-f0-9]{32}$/.test(id) ? `gmail/approvals/${id}` : null;
  useEffect(() => {
    setReview(null);
    setError("");
    if (!path) return;
    const controller = new AbortController();
    request(path, { signal: controller.signal }).then((result) => {
      if (!controller.signal.aborted) setReview(result);
    }).catch((failure) => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [path, request]);

  async function decide(event, action) {
    if (!event.nativeEvent.isTrusted || busy || !review?.confirmation) return;
    setBusy(true);
    setError("");
    try {
      const result = await request(path, { method: "POST", body: { action, confirmation: review.confirmation } });
      setReview((current) => ({ ...current, confirmation: null, status: result.status }));
    } catch (failure) {
      setError(failure.message);
      setReview((current) => ({ ...current, confirmation: null, status: "uncertain" }));
    } finally {
      setBusy(false);
    }
  }

  return <section className="gmail-review" aria-label={t("gmailReview")}>
    <strong>{t("gmailReview")}</strong>
    {!path && <p>{t("gmailUnavailable")}</p>}
    {path && !review && !error && <p role="status">{t("gmailLoading")}</p>}
    {review && <>
      <dl>
        <dt>{t("gmailFrom")}</dt><dd dir="auto">{review.from}</dd>
        <dt>{t("gmailTo")}</dt><dd dir="auto">{review.to.join(", ")}</dd>
        <dt>{t("gmailSubject")}</dt><dd dir="auto">{review.subject}</dd>
      </dl>
      <div className="gmail-review-body" dir="auto">{review.body}</div>
      {review.confirmation && <div className="gmail-review-actions">
        <button type="button" className="button primary" disabled={busy} onClick={(event) => decide(event, "send")}>{t("gmailSend")}</button>
        <button type="button" className="button" disabled={busy} onClick={(event) => decide(event, "cancel")}>{t("gmailCancel")}</button>
      </div>}
      {busy && <p role="status">{t("gmailSending")}</p>}
      {!busy && !error && review.status !== "pending" && <p role="status">{t(`gmail_${review.status}`)}</p>}
    </>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
