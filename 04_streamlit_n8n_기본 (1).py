import requests
import streamlit as st
import uuid
from typing import Any, Dict, List, Union

st.set_page_config(page_title="n8n Chat", page_icon="🤖", layout="centered")

# --- Sidebar: 설정 ---
st.sidebar.header("n8n 연결 설정")
# ⚠️ 프로덕션용 webhook 권장 (/webhook/) — /webhook-test/는 테스트 에코만 돌려줄 수 있어요.
default_url = "https://jun1984.app.n8n.cloud/webhook/5b8f9c3f-841c-409d-8227-a82244748043"
endpoint = st.sidebar.text_input(
    "Webhook URL",
    value=default_url,
    help="n8n Webhook URL을 입력하세요. (테스트 모드: /webhook-test, 프로덕션 모드: /webhook)",
)

if "session_id" not in st.session_state:
    st.session_state.session_id = "abc"  # 고정 사용 (동적이면: str(uuid.uuid4()))
st.session_state.session_id = st.sidebar.text_input("sessionId", value=st.session_state.session_id)

if st.sidebar.button("대화 초기화"):
    st.session_state.messages = []
    st.rerun()

# --- 대화 기록 초기화 ---
if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "assistant", "content": "안녕하세요! n8n과 연결된 챗봇입니다. 무엇을 도와드릴까요?"}
    ]


def extract_reply(data: Union[Dict[str, Any], List[Any]]) -> str:
    """
    n8n/LLM 응답에서 텍스트를 최대한 안전하게 추출.
    지원 형태:
      - {"output": "..."}
      - [{"message": {"content": "..."}}]
      - {"choices":[{"message":{"content":"..."}}]}  # OpenAI style
      - 테스트 에코 감지: {"executionMode":"test", "query": {...}}
    """
    # 케이스 A: 딕셔너리
    if isinstance(data, dict):
        # 테스트 에코 감지
        if data.get("executionMode") == "test":
            q = data.get("query", {})
            ask = q.get("chatInput") or q or {}
            return (
                "🧪 현재 **/webhook-test**(테스트) 엔드포인트에서 에코 응답을 받았어요.\n\n"
                f"- 전달된 질문: `{ask}`\n"
                "- 실제 응답을 받으려면:\n"
                "  1) n8n 워크플로우를 **활성화(Active)** 하고\n"
                "  2) **/webhook/** 엔드포인트를 사용하거나\n"
                "  3) 워크플로우 마지막에 **Respond to Webhook / HTTP Response** 노드를 추가해 JSON을 반환하세요.\n"
                "  \n예시 반환 JSON: `{\"output\": \"안녕하세요! 어떻게 도와드릴까요?\"}`"
            )

        # 일반 출력 키
        if "output" in data:
            return str(data["output"])

        # OpenAI 스타일
        if "choices" in data and isinstance(data["choices"], list) and data["choices"]:
            choice0 = data["choices"][0]
            msg = choice0.get("message", {})
            if "content" in msg:
                return str(msg["content"])

        # message.content 바로 들어오는 경우
        msg = data.get("message")
        if isinstance(msg, dict) and "content" in msg:
            return str(msg["content"])

    # 케이스 B: 리스트 (n8n OpenAI Chat 노드 array 스타일)
    if isinstance(data, list) and data:
        first = data[0]
        if isinstance(first, dict):
            msg = first.get("message", {})
            if isinstance(msg, dict) and "content" in msg:
                return str(msg["content"])

    # 예상 못한 구조 → 원본 노출
    return f"[주의] 응답 구조가 예상과 다릅니다: {data}"


# --- Helper: n8n 호출 ---
def ask_n8n(webhook_url: str, prompt: str, session_id: str, timeout: int = 60) -> str:
    """
    n8n Webhook (GET) 호출. 다양한 응답 구조를 처리.
    """
    try:
        r = requests.get(
            webhook_url,
            params={"chatInput": prompt, "sessionId": session_id},
            timeout=timeout,
        )
        r.raise_for_status()
        data = r.json()
        return extract_reply(data)

    except requests.exceptions.Timeout:
        return "⏱️ 요청 시간이 초과됐어요. n8n 워크플로가 오래 걸리는지 확인해 주세요."
    except requests.exceptions.RequestException as e:
        return f"❌ 요청 중 오류가 발생했어요: {e}"
    except ValueError:
        return "❌ JSON 파싱에 실패했어요. n8n이 JSON을 반환하는지 확인해 주세요."


# --- UI: 제목 ---
st.title("🤖 n8n Chat (Streamlit)")

# --- 이전 메시지 렌더 ---
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# --- 입력창 ---
user_input = st.chat_input("메시지를 입력하세요…")

if user_input:
    # 1) 사용자 메시지 추가 & 표시
    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    # 2) n8n에 질의
    with st.chat_message("assistant"):
        with st.spinner("n8n에 물어보는 중…"):
            reply = ask_n8n(endpoint, user_input, st.session_state.session_id)
        st.markdown(reply)

    # 3) 어시스턴트 메시지 저장
    st.session_state.messages.append({"role": "assistant", "content": reply})
