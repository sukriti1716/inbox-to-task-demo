import logging
from functools import wraps
from time import monotonic
from typing import TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from clarification import clarify_request
from github_client import GitHubClient
from resolution_agent import ResolutionAgent
from supervisor_agent import SupervisorAgent
from task_agent import TaskAgent
from thread_agent import ThreadAgent

log = logging.getLogger(__name__)

thread_agent = ThreadAgent()
supervisor_agent = SupervisorAgent()
task_agent = TaskAgent()
resolution_agent = ResolutionAgent()


class InboxState(TypedDict, total=False):
    thread: dict
    summary: dict
    supervisor: dict
    draft: dict
    issue: dict
    resolution: dict
    pull_request: dict
    status: str
    review_feedback: str


def measured(node):
    @wraps(node)
    def call(state):
        started = monotonic()
        try:
            return node(state)
        except Exception as exc:
            log.warning(
                "node=%s error_type=%s",
                node.__name__,
                type(exc).__name__,
            )
            raise
        finally:
            log.info(
                "node=%s elapsed_ms=%.0f",
                node.__name__,
                (monotonic() - started) * 1000,
                )

    return call


@measured
def read_thread(state: InboxState):
    return {"summary": thread_agent.analyze(state["thread"])}


@measured
def review_request(state: InboxState):
    decision = supervisor_agent.review(state["thread"], state["summary"])
    return {"supervisor": decision, "status": decision["route"]}


@measured
def prepare_draft(state: InboxState):
    draft = task_agent.draft(
        state["summary"],
        feedback=state.get("review_feedback", ""),
    )
    return {"draft": draft, "status": "draft_ready"}


def review_result(
        answer,
        approved_status: str,
        regenerate_status: str,
) -> InboxState:
    # Accept plain "approve"/"reject" from the earlier CLI as well.
    if isinstance(answer, str):
        answer = {"decision": answer}

    if not isinstance(answer, dict):
        raise ValueError("Expected an approval decision")

    decision = answer.get("decision")
    if decision == "approve":
        return {"status": approved_status, "review_feedback": ""}

    if decision == "reject":
        feedback = answer.get("feedback", "")
        if not isinstance(feedback, str):
            raise ValueError("Review feedback must be text")

        return {
            "status": regenerate_status,
            "review_feedback": feedback.strip(),
        }

    raise ValueError("Expected approve or reject")


def approve_issue(state: InboxState):
    answer = interrupt({
        "review": "issue",
        "draft": state["draft"],
    })
    return review_result(answer, "issue_approved", "redraft_issue")


def publish_issue(state: InboxState, config: RunnableConfig):
    run_id = config["configurable"]["thread_id"]
    issue = GitHubClient().create_issue(run_id, state["draft"])
    return {"issue": issue, "status": "issue_published"}


@measured
def resolve_issue(state: InboxState):
    client = GitHubClient()
    if state["issue"]["repository"] != client.repository:
        raise ValueError("The configured GitHub repository changed")

    issue = client.issue(state["issue"]["number"])
    issue["original_action"] = state["summary"]["action"]

    proposal = resolution_agent.propose(
        issue,
        client.file(),
        client.target_path,
        reviewer_feedback=state.get("review_feedback", ""),
    )
    return {"resolution": proposal, "status": proposal["status"]}


def approve_fix(state: InboxState):
    proposal = state["resolution"]
    answer = interrupt({
        "review": "fix",
        "path": proposal["path"],
        "diff": proposal["diff"],
        "citations": proposal["citations"],
    })
    return review_result(answer, "fix_approved", "regenerate_fix")


def publish_pr(state: InboxState, config: RunnableConfig):
    run_id = config["configurable"]["thread_id"]
    pr = GitHubClient().open_draft_pr(
        run_id,
        state["issue"],
        state["resolution"],
    )
    return {"pull_request": pr, "status": "draft_pr_opened"}


def status(state: InboxState):
    return state["status"]


def build_graph(checkpointer):
    builder = StateGraph(InboxState)

    for node in (
            read_thread,
            review_request,
            clarify_request,
            prepare_draft,
            approve_issue,
            publish_issue,
            resolve_issue,
            approve_fix,
            publish_pr,
    ):
        builder.add_node(node.__name__, node)

    builder.add_edge(START, "read_thread")
    builder.add_edge("read_thread", "review_request")

    builder.add_conditional_edges("review_request", status, {
        "ready": "prepare_draft",
        "clarify": "clarify_request",
        "no_action": END,
        "outside_scope": END,
    })

    # The clarification node adds your answer to the workflow's thread.
    # Read the updated thread and reassess the request before drafting.
    builder.add_edge("clarify_request", "read_thread")

    builder.add_edge("prepare_draft", "approve_issue")
    builder.add_conditional_edges("approve_issue", status, {
        "issue_approved": "publish_issue",
        "redraft_issue": "prepare_draft",
    })

    builder.add_edge("publish_issue", "resolve_issue")
    builder.add_conditional_edges("resolve_issue", status, {
        "fix_proposed": "approve_fix",
        "blocked": END,
    })

    builder.add_conditional_edges("approve_fix", status, {
        "fix_approved": "publish_pr",
        "regenerate_fix": "resolve_issue",
    })

    builder.add_edge("publish_pr", END)
    return builder.compile(checkpointer=checkpointer)