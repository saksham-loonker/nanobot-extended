"""Streamlit UI for local Gmail inbox."""

from __future__ import annotations

import json

import streamlit as st

from nanobot.config.loader import load_config
from nanobot.gmail.client import build_gmail_service
from nanobot.gmail.compose import build_mime_message
from nanobot.gmail.store import EmailStore
from nanobot.gmail.sync import sync_inbox


def _setup_style() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;600&display=swap');
        html, body, [class*="css"]  {
            font-family: 'Space Grotesk', sans-serif;
        }
        .nb-title {
            font-size: 32px;
            font-weight: 600;
            letter-spacing: 0.5px;
        }
        .nb-sub {
            color: #5f6b7a;
            margin-top: -6px;
        }
        .nb-card {
            background: linear-gradient(135deg, #f5f7fb 0%, #eef2f7 100%);
            border: 1px solid #e3e8f0;
            padding: 12px 16px;
            border-radius: 12px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    st.set_page_config(page_title="nanobot Gmail", layout="wide")
    _setup_style()

    cfg = load_config().channels.gmail
    store = EmailStore()

    st.markdown("<div class='nb-title'>nanobot Gmail</div>", unsafe_allow_html=True)
    st.markdown("<div class='nb-sub'>Local inbox with categorization and drafts</div>", unsafe_allow_html=True)

    if not st.session_state.get("initial_sync"):
        service = build_gmail_service(cfg)
        sync_inbox(service, store, cfg, max_results=200)
        st.session_state["initial_sync"] = True

    with st.sidebar:
        st.header("Inbox")
        search = st.text_input("Search", "")
        if st.button("Sync inbox"):
            service = build_gmail_service(cfg)
            synced = sync_inbox(service, store, cfg, max_results=200)
            st.success(f"Synced {synced} messages")

        categories = store.list_categories()
        category_options = ["All"] + [c["category"] for c in categories]
        category = st.radio("Category", category_options, index=0)

    left, right = st.columns([1, 2])
    with left:
        st.subheader("Messages")
        selected_id = st.session_state.get("selected_id")
        rows = store.list_emails(
            category=None if category == "All" else category,
            limit=100,
            search=search or None,
        )
        for row in rows:
            label = f"{row.get('subject') or '(no subject)'}"
            if st.button(label, key=f"msg-{row['id']}"):
                st.session_state["selected_id"] = row["id"]
                selected_id = row["id"]

    with right:
        st.subheader("Details")
        if not selected_id:
            st.info("Select a message to view details.")
            return

        email = store.get_email(selected_id)
        if not email:
            st.warning("Message not found in store.")
            return

        st.markdown("<div class='nb-card'>", unsafe_allow_html=True)
        st.write(f"From: {email.get('sender')}")
        st.write(f"To: {email.get('recipient')}")
        st.write(f"Subject: {email.get('subject')}")
        st.write(f"Date: {email.get('date')}")
        st.write(f"Category: {email.get('category')}")
        st.markdown("</div>", unsafe_allow_html=True)
        st.markdown("### Body")
        st.write(email.get("body") or email.get("snippet") or "")

        st.markdown("### Draft Reply")
        reply_body = st.text_area("Draft", height=200, key="reply_body")
        confirm_send = st.checkbox("I explicitly confirm sending this email")

        if st.button("Save Draft"):
            service = build_gmail_service(cfg)
            subject = email.get("subject") or ""
            if not subject.lower().startswith("re:"):
                subject = f"Re: {subject}"
            to_addr = email.get("sender", "")
            mime = build_mime_message(
                to_addr=to_addr,
                subject=subject,
                body=reply_body,
                in_reply_to=email.get("message_id_header") or None,
                references=email.get("references") or None,
            )
            body = {"message": {**mime, "threadId": email.get("thread_id")}}
            draft = service.users().drafts().create(userId=cfg.user_id, body=body).execute()
            store.save_draft(
                draft_id=draft.get("id", ""),
                message_id=email.get("id", ""),
                thread_id=email.get("thread_id", ""),
                to_addr=to_addr,
                subject=subject,
                body=reply_body,
            )
            st.success("Draft saved.")

        if st.button("Send Email"):
            if not confirm_send:
                st.warning("Check the confirmation box before sending.")
            else:
                service = build_gmail_service(cfg)
                subject = email.get("subject") or ""
                if not subject.lower().startswith("re:"):
                    subject = f"Re: {subject}"
                to_addr = email.get("sender", "")
                mime = build_mime_message(
                    to_addr=to_addr,
                    subject=subject,
                    body=reply_body,
                    in_reply_to=email.get("message_id_header") or None,
                    references=email.get("references") or None,
                )
                body = {"raw": mime["raw"], "threadId": email.get("thread_id")}
                service.users().messages().send(userId=cfg.user_id, body=body).execute()
                st.success("Email sent.")

        st.markdown("### Raw Metadata")
        if st.checkbox("Show raw JSON"):
            raw_json = email.get("raw_json") or "{}"
            try:
                st.json(json.loads(raw_json))
            except Exception:
                st.text(raw_json)


if __name__ == "__main__":
    main()
