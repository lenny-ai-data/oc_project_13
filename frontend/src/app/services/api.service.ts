import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

// ========== INTERFACES ==========
// Réponses de l'API FastAPI (backend/main.py), champs nommés comme dans le JSON reçu

export interface Opening {
  eco: string;
  name: string;
}

export interface TheoryMove {
  san: string;
  uci: string;
  games: number;
  white_pct: number;
  draws_pct: number;
  black_pct: number;
}

export interface MovesResponse {
  fen: string;
  // null quand la position n'est plus dans la théorie
  opening: Opening | null;
  moves: TheoryMove[];
}

export interface Evaluation {
  // cp = centipawns, mate = nombre de coups avant le mat ; du point de vue des Blancs
  type: 'cp' | 'mate';
  value: number;
}

export interface BestMove {
  uci: string;
  san: string;
}

export interface EvaluationResponse {
  fen: string;
  evaluation: Evaluation;
  // null quand la partie est terminée (mat ou pat)
  best_move: BestMove | null;
}

export interface Video {
  title: string;
  channel: string;
  published_at: string;
  views: number;
  thumbnail: string;
  url: string;
  embed_url: string;
}

export interface VideosResponse {
  opening: string;
  videos: Video[];
}

export interface AgentResponse {
  fen: string;
  thread_id: string;
  answer: string;
  tools_used: string[];
}

// ========== SERVICE ==========

@Injectable({ providedIn: 'root' })
export class ApiService {

  // Adresse relative : relayée vers le backend par le proxy (proxy.conf.json)
  private readonly baseUrl = '/api/v1';

  constructor(private http: HttpClient) {}

  // Coups théoriques joués par les maîtres dans la position (Lichess)
  public getMoves(fen: string): Observable<MovesResponse> {
    // encodeURI garde les « / » du FEN et encode ses espaces
    const url = `${this.baseUrl}/moves/${encodeURI(fen)}`;
    return this.http.get<MovesResponse>(url);
  }

  // Évaluation de la position par Stockfish et meilleur coup
  public getEvaluation(fen: string): Observable<EvaluationResponse> {
    const url = `${this.baseUrl}/evaluate/${encodeURI(fen)}`;
    return this.http.get<EvaluationResponse>(url);
  }

  // Vidéos YouTube explicatives sur une ouverture ; liste vide si aucune
  public getVideos(opening: string): Observable<VideosResponse> {
    const url = `${this.baseUrl}/videos/${encodeURIComponent(opening)}`;
    return this.http.get<VideosResponse>(url);
  }

  // Conseil de l'agent ; threadId absent = nouvelle conversation, question absente = question par défaut
  public askAgent(fen: string, question?: string, threadId?: string): Observable<AgentResponse> {
    const url = `${this.baseUrl}/agent`;
    const body = { fen: fen, question: question, thread_id: threadId };
    return this.http.post<AgentResponse>(url, body);
  }
}
