"""Test du graphe LangGraph avec un LLM simulé et une mémoire en RAM (sans Mistral ni MongoDB)."""

# --- IMPORT MODULES ----------------------------------
import json

import agent
import chess
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

# --- CONSTANTES ----------------------------------
START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


# --- FONCTIONS ----------------------------------
class FakeLLM:
    """LLM simulé : demande l'outil lichess_theory, puis répond, puis répond encore."""

    def __init__(self, **kwargs):
        tool_call = {"name": "lichess_theory", "args": {"fen": START_FEN}, "id": "appel-1"}
        self.responses = iter(
            [
                AIMessage(content="", tool_calls=[tool_call]),
                AIMessage(content="Joue e4."),
                AIMessage(content="Je t'ai conseillé e4."),
            ]
        )
        self.received = []

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.received.append(messages)
        return next(self.responses)


def test_describe_position():
    """Le LLM reçoit le FEN, le camp au trait et les coups légaux en notation SAN."""
    description = agent.describe_position(chess.Board(START_FEN))
    assert START_FEN in description
    assert "Trait aux Blancs" in description
    assert "Nf3" in description


def test_opening_knowledge(monkeypatch):
    """L'outil RAG renvoie les extraits trouvés, ou l'erreur au LLM au lieu de faire échouer l'agent."""
    monkeypatch.setattr(agent, "search_articles", lambda query, limit: [{"title": "Gambit Evans"}])
    assert agent.opening_knowledge.invoke({"query": "gambit Evans"}) == {"extracts": [{"title": "Gambit Evans"}]}

    def raise_error(query, limit):
        raise agent.RagError("Milvus indisponible")

    monkeypatch.setattr(agent, "search_articles", raise_error)
    assert agent.opening_knowledge.invoke({"query": "gambit Evans"}) == {"error": "Milvus indisponible"}


def test_opening_videos(monkeypatch):
    """L'outil vidéo résume au LLM le titre et la chaîne, et garde les vidéos complètes pour l'interface."""
    video = {"title": "Italian Game", "channel": "Chess Club", "url": "https://youtu.be/1", "views": 50000}
    # Appel au format du LLM : l'outil répond alors par un ToolMessage, comme dans le graphe
    tool_call = {"name": "opening_videos", "args": {"opening": "Italian Game"}, "id": "appel-1", "type": "tool_call"}

    monkeypatch.setattr(agent, "search_videos", lambda opening: [video])
    message = agent.opening_videos.invoke(tool_call)
    assert json.loads(message.content) == {"videos": [{"title": "Italian Game", "channel": "Chess Club"}]}
    assert agent.found_videos([message]) == [video]

    # Panne de YouTube : l'erreur est rendue au LLM, aucune vidéo à afficher
    def raise_error(opening):
        raise agent.YoutubeError("Quota YouTube atteint")

    monkeypatch.setattr(agent, "search_videos", raise_error)
    message = agent.opening_videos.invoke(tool_call)
    assert json.loads(message.content) == {"error": "Quota YouTube atteint"}
    assert agent.found_videos([message]) == []


def test_graph_uses_tool_and_remembers_conversation(monkeypatch):
    """Le graphe exécute l'outil demandé par le LLM, puis garde l'historique du même thread_id."""
    fake_llm = FakeLLM()
    monkeypatch.setattr(agent, "ChatMistralAI", lambda **kwargs: fake_llm)
    monkeypatch.setattr(agent, "get_theory_moves", lambda fen: {"opening": None, "moves": []})

    graph = agent.build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": "partie-1"}}

    # Premier échange : LLM -> outil -> LLM
    result = graph.invoke({"messages": [HumanMessage("Que jouer ?")]}, config)
    turn = agent.last_turn(result["messages"])
    tool_names = [message.name for message in turn if message.type == "tool"]
    assert tool_names == ["lichess_theory"]
    assert result["messages"][-1].text == "Joue e4."

    # Second échange : l'historique du premier est renvoyé au LLM, sans dupliquer le prompt système
    graph.invoke({"messages": [HumanMessage("Que m'as-tu conseillé ?")]}, config)
    last_call = fake_llm.received[-1]
    assert last_call[0].content == agent.SYSTEM_PROMPT
    assert [message.type for message in last_call].count("system") == 1
    assert len(last_call) == 6
