"""Agent LangGraph : le LLM Mistral choisit les outils (Lichess, Stockfish) puis conseille le joueur."""

# --- IMPORT MODULES ----------------------------------
import os

import chess
import httpx
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_mistralai import ChatMistralAI
from langgraph.errors import GraphRecursionError
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from services.board import validate_fen
from services.engine import EngineError, evaluate_position
from services.lichess import LichessError, get_theory_moves

# --- CONSTANTES ----------------------------------
# LLM
DEFAULT_MODEL = "mistral-large-4"
# Raisonnement réduit : plus rapide, et évite que le modèle rappelle les mêmes outils
REASONING_EFFORT = "low"
TIMEOUT_SECONDS = 60
# Nombre maximal d'étapes du graphe, pour éviter une boucle sans fin
RECURSION_LIMIT = 10

DEFAULT_QUESTION = "Quels coups me conseilles-tu dans cette position ?"

SYSTEM_PROMPT = """Tu es un entraîneur d'échecs de la Fédération Française des Échecs.
Tu aides de jeunes joueurs à apprendre les ouvertures.

Méthode :
- Consulte toujours d'abord la théorie avec l'outil lichess_theory.
- Si aucun coup théorique n'est trouvé, la partie est sortie de la théorie :
  évalue alors la position avec l'outil stockfish_evaluation.
- N'appelle jamais deux fois le même outil : ses résultats restent valables.
  Dès que tu as les informations nécessaires, rédige ta réponse.
- Ne propose jamais un coup absent de la liste des coups légaux.

Réponse : en français, en notation algébrique (ex. Cf3, Fc4), claire et pédagogique,
en quelques paragraphes courts. Cite le nom de l'ouverture quand il est connu."""


# --- FONCTIONS ----------------------------------
class AgentError(Exception):
    """Erreur lors de l'exécution de l'agent."""


@tool
def lichess_theory(fen: str) -> dict:
    """Nom de l'ouverture et coups théoriques joués par les maîtres dans la position (base Lichess)."""
    try:
        board = validate_fen(fen)
        return get_theory_moves(board.fen())
    except (ValueError, LichessError) as error:
        return {"error": str(error)}


@tool
def stockfish_evaluation(fen: str) -> dict:
    """Évaluation de la position par le moteur Stockfish (centipawns, point de vue des Blancs) et meilleur coup."""
    try:
        board = validate_fen(fen)
        return evaluate_position(board)
    except (ValueError, EngineError) as error:
        return {"error": str(error)}


TOOLS = [lichess_theory, stockfish_evaluation]


def describe_position(board: chess.Board) -> str:
    """Décrit la position pour le LLM : FEN, camp au trait, échiquier et coups légaux."""
    side = "Blancs" if board.turn == chess.WHITE else "Noirs"
    legal_moves = [board.san(move) for move in board.legal_moves]
    return (
        f"FEN : {board.fen()}\n"
        f"Trait aux {side}\n"
        f"Échiquier (majuscules = Blancs) :\n{board}\n"
        f"Coups légaux : {', '.join(legal_moves)}"
    )


def build_graph():
    """Construit le graphe : nœud agent (LLM) <-> nœud tools, jusqu'à la réponse finale."""
    model = os.getenv("MISTRAL_MODEL", DEFAULT_MODEL)
    llm = ChatMistralAI(
        model=model,
        temperature=0,
        reasoning_effort=REASONING_EFFORT,
        timeout=TIMEOUT_SECONDS,
    )
    llm_with_tools = llm.bind_tools(TOOLS)

    def call_model(state: MessagesState) -> dict:
        """Le LLM répond directement ou demande un outil."""
        response = llm_with_tools.invoke(state["messages"])
        return {"messages": [response]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", call_model)
    graph.add_node("tools", ToolNode(TOOLS))
    graph.add_edge(START, "agent")
    # Vers "tools" si le LLM demande un outil, sinon fin du graphe
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_edge("tools", "agent")
    return graph.compile()


def run_agent(board: chess.Board, question: str) -> dict:
    """Pose la question à l'agent pour cette position, retourne sa réponse et les outils utilisés."""
    messages = [
        SystemMessage(SYSTEM_PROMPT),
        HumanMessage(f"{describe_position(board)}\n\nQuestion : {question}"),
    ]

    try:
        graph = build_graph()
        result = graph.invoke({"messages": messages}, {"recursion_limit": RECURSION_LIMIT})
    except httpx.HTTPError as error:
        raise AgentError(f"Erreur d'appel à l'API Mistral : {error}") from error
    except GraphRecursionError as error:
        raise AgentError("L'agent n'a pas conclu dans le nombre d'étapes autorisé") from error

    tools_used = [message.name for message in result["messages"] if isinstance(message, ToolMessage)]
    # .text garde la réponse finale, sans le bloc de raisonnement du modèle
    answer = result["messages"][-1].text
    return {"answer": answer, "tools_used": tools_used}
