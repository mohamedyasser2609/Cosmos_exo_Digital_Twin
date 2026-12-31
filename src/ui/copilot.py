"""Streamlit review. Keep only report IDs across reruns and reauthorize each read."""
import json

import streamlit as st

from src.ui.data_access import local_request


def review_panel(url, pid, sid):
    key = f"review:{pid}:{sid}"
    with st.expander("Investigate this session · local research and review"):
        focus = st.selectbox("Research focus", ["auto", "performance", "assistance", "fatigue", "hardware"],
                             key=key+"focus")
        draft = None
        if st.button("Investigate selected visit", key=key+"ask"):
            draft = json.loads(local_request(url, "/copilot/ask", {
                "patient_id": pid, "session_id": sid, "focus": focus}))
            st.session_state[key] = draft["report_id"]
        report = st.session_state.get(key)
        if report:
            record = json.loads(local_request(url, f"/patients/{pid}/session/{sid}/reports/{report}"))
            draft = record["draft"]
        if not draft:
            return
        if draft["patient_id"] != pid or draft["session_id"] != sid:
            raise ValueError("Draft identity mismatch")
        st.caption(f"{draft['provenance']} · Role 1 {draft['investigation_mode']} · "
                   f"Role 2 {draft['synthesis_mode']} · evidence {draft['evidence_status']}")
        st.write(draft["evidence"]["query"])
        st.json(draft["observations"], expanded=False)
        st.write(draft["interpretation"])
        st.info(draft["review_check"])
        for warning in draft["limitations"]:
            st.caption(warning)
        for hit in draft["evidence"]["passages"]:
            st.text(hit["title"] + " " + hit["citation_label"])
            st.text(hit["section"] + " · " + hit["text"][:600])
        if not report:
            st.caption("Preview only. Saving requires a review grant and private recording storage.")
            return
        st.caption("Report " + report + " · " + record["decision"])
        if record["decision"] != "pending_review":
            st.text(record["rationale"])
            if record["amendment"]:
                st.text(record["amendment"])
            return
        blocked = draft["hardware"]["blocked"]
        options = ["rejected"] if blocked else ["approved", "modified", "rejected"]
        with st.form(report):
            decision = st.selectbox("Clinical review of this draft only", options, index=None)
            rationale = st.text_area("Reason for decision", max_chars=1000)
            edit = st.text_area("Amendment for a modified draft", max_chars=2000)
            if st.form_submit_button("Record final decision"):
                if not decision or not rationale.strip() or bool(edit.strip()) != (decision == "modified"):
                    st.error("Select a decision, enter a reason and supply an amendment only for modifications.")
                    return
                local_request(url, f"/patients/{pid}/reports", {
                    "session_id": sid, "report_id": report, "decision": decision,
                    "rationale": rationale.strip(), "amendment": edit.strip() or None})
                st.rerun()
