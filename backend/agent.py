"""Agent LangGraph : le LLM Mistral choisit les outils (Lichess, Stockfish, Wikipédia, YouTube) puis conseille le joueur.

La conversation de chaque partie (thread_id) est mémorisée dans MongoDB.
"""

# --- IMPORT MODULES ----------------------------------
import os

import chess
import httpx
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_mistralai import ChatMistralAI
from langgraph.checkpoint.mongodb import MongoDBSaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from services.board import validate_fen
from services.engine import EngineError, evaluate_position
from services.lichess import LichessError, get_theory_moves
from services.rag import RagError, search_articles
from services.youtube import YoutubeError, search_videos

# --- CONSTANTES ----------------------------------
# LLM
DEFAULT_MODEL = "mistral-large-4"
# Raisonnement réduit : plus rapide, et évite que le modèle rappelle les mêmes outils
REASONING_EFFORT = "low"
TIMEOUT_SECONDS = 60
# Nombre maximal d'étapes du graphe, pour éviter une boucle sans fin
RECURSION_LIMIT = 10
# Mémoire
DEFAULT_MONGODB_URI = "mongodb://localhost:27017"
MONGODB_DB = "agent_memory"
MONGODB_TIMEOUT_MS = 5000
# Nombre d'extraits Wikipédia transmis au LLM, pour limiter la taille du contexte
RAG_LIMIT = 3

DEFAULT_QUESTION = "Quels coups me conseilles-tu dans cette position ?"

SYSTEM_PROMPT = """Tu es un entraîneur d'échecs de la Fédération Française des Échecs.
Tu aides de jeunes joueurs à apprendre les ouvertures.

Méthode :
- Consulte toujours d'abord la théorie avec l'outil lichess_theory.
- Si aucun coup théorique n'est trouvé, la partie est sortie de la théorie :
  évalue alors la position avec l'outil stockfish_evaluation.
- Pour expliquer les idées de l'ouverture (plans, pièges, histoire), cherche son nom
  avec l'outil opening_knowledge et appuie-toi sur ces extraits plutôt que sur ta mémoire.
- Quand l'ouverture est connue, cherche des vidéos avec l'outil opening_videos,
  en lui passant le nom anglais de l'ouverture donné par lichess_theory.
  L'interface affiche elle-même les vidéos trouvées : ne recopie ni leurs titres ni leurs liens.
- N'appelle jamais deux fois le même outil : ses résultats restent valables.
  Dès que tu as les informations nécessaires, rédige ta réponse.
- Ne propose jamais un coup absent de la liste des coups légaux.

Réponse : en français, en notation algébrique (ex. Cf3, Fc4), claire et pédagogique,
en quelques paragraphes courts. Cite le nom de l'ouverture quand il est connu,
et l'URL de l'article Wikipédia utilisé. Si tu as cherché des vidéos, termine par une phrase :
des vidéos sont proposées à l'écran, ou aucune vidéo n'a été trouvée."""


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


@tool
def opening_knowledge(query: str) -> dict:
    """Extraits d'articles Wikipédia sur une ouverture (idées, plans, pièges, histoire), recherchés par son nom."""
    try:
        return {"extracts": search_articles(query, RAG_LIMIT)}
    except RagError as error:
        return {"error": str(error)}


# content_and_artifact : l'outil rend un résumé au LLM et, à part, les vidéos complètes pour l'interface
@tool(response_format="content_and_artifact")
def opening_videos(opening: str) -> tuple[dict, list]:
    """Vidéos YouTube explicatives sur une ouverture, recherchées par son nom anglais (ex. Italian Game)."""
    try:
        videos = search_videos(opening)
    except YoutubeError as error:
        return {"error": str(error)}, []

    # Seuls le titre et la chaîne sont utiles au LLM : il ne recopie plus les liens
    summaries = []
    for video in videos:
        summaries.append({"title": video["title"], "channel": video["channel"]})
    return {"videos": summaries}, videos


TOOLS = [lichess_theory, stockfish_evaluation, opening_knowledge, opening_videos]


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


def build_graph(checkpointer: MongoDBSaver):
    """Construit le graphe : nœud agent (LLM) <-> nœud tools, état sauvegardé par le checkpointer."""
    model = os.getenv("MISTRAL_MODEL", DEFAULT_MODEL)
    llm = ChatMistralAI(
        model=model,
        temperature=0,
        reasoning_effort=REASONING_EFFORT,
        timeout=TIMEOUT_SECONDS,
    )
    llm_with_tools = llm.bind_tools(TOOLS)

    def call_model(state: MessagesState) -> dict:
        """Le LLM répond directement ou demande un outil ; le prompt système n'est pas mémorisé."""
        messages = [SystemMessage(SYSTEM_PROMPT)] + state["messages"]
        response = llm_with_tools.invoke(messages)
        return {"messages": [response]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", call_model)
    graph.add_node("tools", ToolNode(TOOLS))
    graph.add_edge(START, "agent")
    # Vers "tools" si le LLM demande un outil, sinon fin du graphe
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_edge("tools", "agent")
    return graph.compile(checkpointer=checkpointer)


def last_turn(messages: list) -> list:
    """Messages du dernier échange : la dernière question du joueur et tout ce qui suit."""
    last_question = 0
    for index, message in enumerate(messages):
        if isinstance(message, HumanMessage):
            last_question = index
    return messages[last_question:]


def found_videos(tool_messages: list) -> list:
    """Vidéos complètes mises de côté par l'outil opening_videos ; liste vide s'il n'a pas été appelé."""
    videos = []
    for message in tool_messages:
        if message.name == "opening_videos" and message.artifact:
            videos = message.artifact
    return videos


def run_agent(board: chess.Board, question: str, thread_id: str) -> dict:
    """Pose la question à l'agent dans la conversation thread_id ; retourne sa réponse, ses outils et ses vidéos."""
    question_message = HumanMessage(f"{describe_position(board)}\n\nQuestion : {question}")
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": RECURSION_LIMIT}
    mongodb_uri = os.getenv("MONGODB_URI", DEFAULT_MONGODB_URI)

    try:
        with MongoClient(mongodb_uri, serverSelectionTimeoutMS=MONGODB_TIMEOUT_MS) as client:
            checkpointer = MongoDBSaver(client, db_name=MONGODB_DB)
            graph = build_graph(checkpointer)
            # Seule la nouvelle question est envoyée, l'historique est rechargé depuis MongoDB
            result = graph.invoke({"messages": [question_message]}, config)
    except httpx.HTTPError as error:
        raise AgentError(f"Erreur d'appel à l'API Mistral : {error}") from error
    except PyMongoError as error:
        raise AgentError("La base MongoDB de la mémoire est indisponible") from error
    except GraphRecursionError as error:
        raise AgentError("L'agent n'a pas conclu dans le nombre d'étapes autorisé") from error

    turn = last_turn(result["messages"])
    tool_messages = [message for message in turn if isinstance(message, ToolMessage)]
    tools_used = [message.name for message in tool_messages]
    # .text garde la réponse finale, sans le bloc de raisonnement du modèle
    answer = result["messages"][-1].text
    return {"answer": answer, "tools_used": tools_used, "videos": found_videos(tool_messages)}
