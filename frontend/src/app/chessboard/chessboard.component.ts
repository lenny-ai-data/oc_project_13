import { Component, ViewChild, OnInit, AfterViewInit, ChangeDetectorRef, ViewEncapsulation } from '@angular/core';
import { Observable, Subject, Subscription, of } from 'rxjs';
import { catchError, debounceTime, distinctUntilChanged, switchMap, tap } from 'rxjs/operators';
import { NgxChessBoardComponent, MoveChange, PieceIconInput, NgxChessBoardModule } from 'ngx-chess-board';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpErrorResponse } from '@angular/common/http';
import { DomSanitizer, SafeResourceUrl } from '@angular/platform-browser';
import { MatToolbarModule } from '@angular/material/toolbar';
import { MatIconModule } from '@angular/material/icon';
import { MatTooltipModule } from '@angular/material/tooltip';
import { MatButtonModule } from '@angular/material/button';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MarkdownModule } from 'ngx-markdown';
import {
  AgentResponse,
  ApiService,
  BestMove,
  Evaluation,
  EvaluationResponse,
  MovesResponse,
  Opening,
  TheoryMove,
  Video
} from '../services/api.service';


// ========== INTERFACES ==========


interface BoardState {
  fen: string;
  pgn: string;
}

// Un échange avec l'agent : la question posée, sa réponse en Markdown et les sources consultées
interface AgentExchange {
  question: string;
  answer: string;
  sources: string;
}

// ========== CONSTANTS ==========

// Délai d'attente d'une position stable, en millisecondes
const FEN_DEBOUNCE_MS = 100;
// Valeur en centipawns donnée à un mat : au-delà de l'échelle de la jauge, qui se remplit entièrement
const MATE_CENTIPAWNS = 10000;
// Écart en centipawns sous lequel la position est dite équilibrée
const BALANCED_CENTIPAWNS = 30;
// Seules les adresses de lecture intégrée de YouTube sont ouvertes dans la page
const YOUTUBE_EMBED_PREFIX = 'https://www.youtube.com/embed/';
// Question envoyée par le bouton de conseil
const ADVICE_QUESTION = 'Quels coups me conseilles-tu dans cette position ?';
// Nom affiché pour chaque outil de l'agent (backend/agent.py)
const TOOL_LABELS: Record<string, string> = {
  lichess_theory: 'coups des maîtres (Lichess)',
  stockfish_evaluation: 'évaluation Stockfish',
  opening_knowledge: 'articles Wikipédia',
  opening_videos: 'vidéos YouTube'
};

// ========== COMPONENT ==========

@Component({
  selector: 'app-root',
  templateUrl: './chessboard.component.html',
  styleUrls: ['./chessboard.component.scss'],
  encapsulation: ViewEncapsulation.None,
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    NgxChessBoardModule,
    MatToolbarModule,
    MatIconModule,
    MatTooltipModule,
    MatButtonModule,
    MatProgressBarModule,
    MarkdownModule
  ]
})
export class ChessBoardComponent implements OnInit, AfterViewInit {

  @ViewChild('board') boardManager!: NgxChessBoardComponent;


  // ========== PROPERTIES ==========

  // Chess board configuration
  public fen = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
  public pgn = '';
  public pgnMoves: string[] = [];
  public size = 200;
  public darkTileColor = '#B58863';
  public lightTileColor = '#F0D9B5';

  // Data arrays
  public moves: TheoryMove[] = [];

  // Coups théoriques : ouverture, état de chargement et message d'erreur
  public opening: Opening | null = null;
  public isLoadingMoves = false;
  public movesError = '';

  // Évaluation Stockfish, demandée quand la position est sortie de la théorie
  public isOutOfTheory = false;
  public evaluation: Evaluation | null = null;
  public bestMove: BestMove | null = null;
  public evaluationLabel = '';
  public isLoadingEvaluation = false;
  public evaluationError = '';

  // Dernières vidéos proposées par l'agent ; selectedVideo est celle lue dans la page
  public videos: Video[] = [];
  public selectedVideo: Video | null = null;
  public selectedVideoUrl: SafeResourceUrl | null = null;

  // Agent : question en cours de saisie et échanges de la partie, le plus récent en premier
  public agentQuestion = '';
  public agentExchanges: AgentExchange[] = [];
  public isLoadingAgent = false;
  public agentError = '';



  // ========== PRIVATE PROPERTIES ==========
  // Identifiant de la conversation, donné par l'API à la première réponse et gardé jusqu'à la réinitialisation
  private agentThreadId: string | undefined = undefined;
  // Requête en cours vers l'agent, pour pouvoir l'abandonner à la réinitialisation
  private agentSubscription: Subscription | null = null;
  private boardStates: BoardState[] = [];
  private fenUpdateSubject = new Subject<string>();


  // ========== PIECE ICONS ==========
  public icons: PieceIconInput = {
    blackBishopUrl: 'assets/pieces/Chess_bdt45.svg',
    blackKingUrl: 'assets/pieces/Chess_kdt45.svg',
    blackKnightUrl: 'assets/pieces/Chess_ndt45.svg',
    blackPawnUrl: 'assets/pieces/Chess_pdt45.svg',
    blackQueenUrl: 'assets/pieces/Chess_qdt45.svg',
    blackRookUrl: 'assets/pieces/Chess_rdt45.svg',
    whiteBishopUrl: 'assets/pieces/Chess_blt45.svg',
    whiteKingUrl: 'assets/pieces/Chess_klt45.svg',
    whiteKnightUrl: 'assets/pieces/Chess_nlt45.svg',
    whitePawnUrl: 'assets/pieces/Chess_plt45.svg',
    whiteQueenUrl: 'assets/pieces/Chess_qlt45.svg',
    whiteRookUrl: 'assets/pieces/Chess_rlt45.svg',
  };

  // ========== CONSTRUCTOR ==========
  constructor(
    private cdr: ChangeDetectorRef,
    private api: ApiService,
    private sanitizer: DomSanitizer
  ) {}



  ngOnInit(): void {
    // Une requête par nouvelle position ; switchMap annule la précédente si elle est encore en cours
    this.fenUpdateSubject.pipe(
      // Pour revenir en arrière, l'échiquier rejoue la partie : seule la position finale est gardée
      debounceTime(FEN_DEBOUNCE_MS),
      distinctUntilChanged(),
      tap(() => this.startLoadingMoves()),
      switchMap(fen => this.loadPosition(fen))
    ).subscribe(response => this.showEvaluation(response));

    // Trigger the handler for the initial position.
    this.fenUpdateSubject.next(this.fen);
  }

  // Coups théoriques d'abord, puis évaluation Stockfish si la position est sortie de la théorie
  private loadPosition(fen: string): Observable<EvaluationResponse | null> {
    return this.loadTheoryMoves(fen).pipe(
      tap(response => this.showTheoryMoves(response)),
      switchMap(() => this.loadEvaluation(fen))
    );
  }



  // ========== THEORY MOVES ==========

  private startLoadingMoves(): void {
    this.isLoadingMoves = true;
    this.movesError = '';
    this.evaluationError = '';
  }

  // En cas d'erreur, garde le message et renvoie null pour que l'écoute des positions continue
  private loadTheoryMoves(fen: string): Observable<MovesResponse | null> {
    return this.api.getMoves(fen).pipe(
      catchError((error: HttpErrorResponse) => {
        this.movesError = this.describeError(error);
        return of(null);
      })
    );
  }

  private showTheoryMoves(response: MovesResponse | null): void {
    this.isLoadingMoves = false;
    if (response === null) {
      this.moves = [];
      this.isOutOfTheory = false;
      return;
    }

    this.moves = response.moves;
    this.isOutOfTheory = response.moves.length === 0;
    // Le dernier nom connu est gardé quand la position n'a plus de nom d'ouverture
    if (response.opening !== null) {
      this.opening = response.opening;
    }
  }

  private describeError(error: HttpErrorResponse): string {
    // Message rédigé par l'API (Lichess indisponible, FEN invalide...)
    if (error.error && error.error.detail) {
      return error.error.detail;
    }
    return "Le serveur de l'agent ne répond pas.";
  }



  // ========== STOCKFISH EVALUATION ==========

  // Aucune requête tant que la position est dans la théorie
  private loadEvaluation(fen: string): Observable<EvaluationResponse | null> {
    if (!this.isOutOfTheory) {
      return of(null);
    }

    this.isLoadingEvaluation = true;
    return this.api.getEvaluation(fen).pipe(
      catchError((error: HttpErrorResponse) => {
        this.evaluationError = this.describeError(error);
        return of(null);
      })
    );
  }

  private showEvaluation(response: EvaluationResponse | null): void {
    this.isLoadingEvaluation = false;
    if (response === null) {
      this.evaluation = null;
      this.bestMove = null;
      this.updateEvaluation(0);
      return;
    }

    this.evaluation = response.evaluation;
    this.bestMove = response.best_move;
    // Deuxième champ du FEN : camp au trait (w ou b)
    const whiteToMove = response.fen.split(' ')[1] === 'w';
    const centipawns = this.toCentipawns(response.evaluation, whiteToMove);
    this.evaluationLabel = this.describeEvaluation(response.evaluation, centipawns);
    this.updateEvaluation(centipawns);
  }

  // Évaluation en centipawns du point de vue des Blancs, un mat valant MATE_CENTIPAWNS
  private toCentipawns(evaluation: Evaluation, whiteToMove: boolean): number {
    if (evaluation.type === 'cp') {
      return evaluation.value;
    }
    if (evaluation.value > 0) {
      return MATE_CENTIPAWNS;
    }
    if (evaluation.value < 0) {
      return -MATE_CENTIPAWNS;
    }
    // Mat en 0 coup : le camp au trait est déjà mat
    return whiteToMove ? -MATE_CENTIPAWNS : MATE_CENTIPAWNS;
  }

  // Texte affiché à côté de la jauge : l'évaluation ne repose jamais sur la couleur seule
  private describeEvaluation(evaluation: Evaluation, centipawns: number): string {
    const side = centipawns > 0 ? 'Blancs' : 'Noirs';

    if (evaluation.type === 'mate') {
      if (evaluation.value === 0) {
        return `Échec et mat, victoire des ${side}`;
      }
      return `Mat en ${Math.abs(evaluation.value)} pour les ${side}`;
    }

    // En pions, avec la virgule décimale française : +0,39
    const sign = centipawns > 0 ? '+' : '';
    const pawns = (centipawns / 100).toFixed(2).replace('.', ',');
    if (Math.abs(centipawns) < BALANCED_CENTIPAWNS) {
      return `${sign}${pawns} : position équilibrée`;
    }
    return `${sign}${pawns} : avantage aux ${side}`;
  }

  public playBestMove(): void {
    if (this.bestMove !== null) {
      this.boardManager.move(this.bestMove.uci);
    }
  }



  // ========== VIDEOS ==========

  public playVideo(video: Video): void {
    if (!video.embed_url.startsWith(YOUTUBE_EMBED_PREFIX)) {
      return;
    }

    this.selectedVideo = video;
    const url = `${video.embed_url}?autoplay=1`;
    // Angular refuse par défaut l'adresse d'un iframe : celle-ci est vérifiée juste au-dessus
    this.selectedVideoUrl = this.sanitizer.bypassSecurityTrustResourceUrl(url);
  }

  public closeVideo(): void {
    this.selectedVideo = null;
    this.selectedVideoUrl = null;
  }



  // ========== AGENT ==========

  public askAdvice(): void {
    this.askAgent(ADVICE_QUESTION);
  }

  public askQuestion(): void {
    const question = this.agentQuestion.trim();
    if (question === '') {
      return;
    }

    this.agentQuestion = '';
    this.askAgent(question);
  }

  // L'agent n'est interrogé qu'à la demande : sa réponse prend une dizaine de secondes
  private askAgent(question: string): void {
    this.isLoadingAgent = true;
    this.agentError = '';

    const request = this.api.askAgent(this.fen, question, this.agentThreadId);
    this.agentSubscription = request.subscribe({
      next: response => this.showAgentAnswer(question, response),
      error: (error: HttpErrorResponse) => this.showAgentError(error)
    });
  }

  private showAgentAnswer(question: string, response: AgentResponse): void {
    this.isLoadingAgent = false;
    // Même identifiant renvoyé aux questions suivantes : l'agent se souvient de la conversation
    this.agentThreadId = response.thread_id;

    const exchange: AgentExchange = {
      question: question,
      answer: response.answer,
      sources: this.describeTools(response.tools_used)
    };
    this.agentExchanges.unshift(exchange);

    // Un seul bloc de vidéos : remplacé seulement quand l'agent en a cherché de nouvelles
    if (response.videos.length > 0) {
      this.videos = response.videos;
    }
  }

  private showAgentError(error: HttpErrorResponse): void {
    this.isLoadingAgent = false;
    this.agentError = this.describeError(error);
  }

  // Noms lisibles des outils utilisés par l'agent, chacun cité une seule fois
  private describeTools(tools: string[]): string {
    const labels: string[] = [];
    for (const tool of tools) {
      const label = TOOL_LABELS[tool] || tool;
      if (!labels.includes(label)) {
        labels.push(label);
      }
    }
    return labels.join(', ');
  }

  // Nouvelle partie, nouvelle conversation : la réponse encore attendue est abandonnée
  private resetAgent(): void {
    if (this.agentSubscription !== null) {
      this.agentSubscription.unsubscribe();
      this.agentSubscription = null;
    }

    this.agentThreadId = undefined;
    this.agentExchanges = [];
    this.agentQuestion = '';
    this.isLoadingAgent = false;
    this.agentError = '';
    this.videos = [];
    this.closeVideo();
  }



  ngAfterViewInit(): void {
    this.setBoardSize();
  }



// méthode onMoveClick pour mettre à jour l'index du coup actuel
public onMoveClick(clickedMove: any): void {

  const index = this.pgnMoves.indexOf(clickedMove);
  if (index !== -1) {
    this.currentMoveIndex = index;
    const previousMoves = this.pgnMoves.slice(0, index + 1);
    this.pgn = previousMoves.join(' ');
    this.pgnMoves = this.pgn.split(/\s+/);
    this.setPgn();
    this.boardStates.length = this.countMoves(this.pgn);
    this.fen = this.boardManager.getFEN();
    this.fenUpdateSubject.next(this.fen);
    this.cdr.detectChanges();
  }
}





  // ========== BOARD MANAGEMENT ==========

// moveCallback pour mettre à jour l'index
public moveCallback(move: MoveChange): void {
  this.updateBoardState();
  this.currentMoveIndex = this.pgnMoves.length - 1;
  this.handleMoveChange();
}


// Propriétés pour la jauge d'évaluation
currentEvaluation: number = 0;
public whiteFillHeight: number = 0;
public blackFillHeight: number = 0;

// Méthode pour mettre à jour l'évaluation
updateEvaluation(centipawns: number) {
  this.currentEvaluation = centipawns;
  this.updateGaugeFillHeights(); // Call the new method here
}

// New method to calculate gauge fill heights
private updateGaugeFillHeights(): void {
  const clampedCP = Math.max(-1000, Math.min(1000, this.currentEvaluation));
  const normalizedEval = (clampedCP + 1000) / 2000; // 0 for -1000, 0.5 for 0, 1 for 1000

  this.whiteFillHeight = normalizedEval * this.size;
  this.blackFillHeight = (1 - normalizedEval) * this.size;

  this.cdr.detectChanges(); // Ensure view updates
}

  private updateBoardState(): void {
    this.fen = this.boardManager.getFEN();
    this.pgn = this.boardManager.getPGN();
    this.pgnMoves = this.pgn.split(/\s+/);

    this.boardStates.push({ fen: this.fen, pgn: this.pgn });
  }

  private handleMoveChange(): void {
    this.fenUpdateSubject.next(this.fen);
  }


public currentMoveIndex = 0;

  public loadPreviousPosition(): void {
    if (this.boardStates.length === 0) {
      this.resetToInitialPosition();
    } else if (this.boardStates.length === 1) {
      this.resetBoard();
    } else if (this.boardStates.length > 1) {
      this.goToPreviousMove();
    }
  }

  private resetToInitialPosition(): void {
    this.pgn = "";
    this.pgnMoves = [];
    this.loadGameDataForInitialPosition();
  }

  private resetBoard(): void {
    this.boardStates.length = 0;
    this.reset();
    this.pgn = "";
    this.pgnMoves = [];
    this.setPgn();
    this.loadGameDataForInitialPosition();
  }



  private goToPreviousMove(): void {
        this.pgn = this.removeLastMove(this.pgn);
        this.setPgn();
        this.fen = this.boardManager.getFEN(); // Récupérer le FEN mis à jour
        this.pgnMoves = this.pgn.split(/\s+/);
        this.boardStates.length = this.countMoves(this.pgn);
        this.fenUpdateSubject.next(this.fen);
      }

  private loadGameDataForInitialPosition(): void {
    const initialFen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
    this.fenUpdateSubject.next(initialFen);
  }

  public reset(): void {
    this.boardManager.reset();
    this.resetComponentState();
    this.loadGameDataForInitialPosition();
    this.fen = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
  }

  
  

  private resetComponentState(): void {
  this.pgn = ''; // Clears the PGN
  this.setPgn(); // Updates the board to initial state (empty PGN)
  this.pgnMoves = []; // Clears individual moves
  this.boardStates.length = 0; // Clears the entire boardStates history
  this.opening = null;
  this.resetAgent();
  this.updateEvaluation(0);
}


  // ========== BOARD SIZE MANAGEMENT ==========

  private setBoardSize(): void {
    this.size = window.innerWidth * (window.innerHeight > window.innerWidth ? 0.92 : 0.24);
    this.cdr.detectChanges();
  }

 

  public playMoveFromSan(san: string): void {
    const move = this.moves.find(m => m.san === san);
    if (move) {
      // Handle castling UCI notation corrections
      if (move.san === 'O-O') {
        if (move.uci === 'e1h1') move.uci = 'e1g1';
        if (move.uci === 'e8h8') move.uci = 'e8g8';
      }
      if (move.san === 'O-O-O') {
        if (move.uci === 'e1a1') move.uci = 'e1c1';
        if (move.uci === 'e8a8') move.uci = 'e8c8';
      }
      this.boardManager.move(move.uci);
    }
  }




  public isClickable(move: string): boolean {
    return !/[.=+]/.test(move);
  }

  public setPgn(): void {
    this.boardManager.setPGN(this.pgn);
  }

  private countMoves(pgn: string): number {
    const lines = pgn.split('\n');
    const gameContent = lines.filter(line => !line.trim().startsWith('[')).join(' ');
    const cleanedContent = gameContent.replace(/(\d+\.)/g, '').replace(/[{}()]/g, '');
    const moves = cleanedContent.split(/\s+/).filter(move => move.trim() !== '');
    return moves.length;
  }

  private removeLastMove(pgn: string): string {
    const lines = pgn.split('\n');
    const gameContent = lines.filter(line => !line.trim().startsWith('[')).join(' ');
    const cleanedContent = gameContent.replace(/(\d+\.)/g, '');
    const moves = cleanedContent.split(/\s+/).filter(move => move.trim() !== '');

    if (moves.length === 0) {
      throw new Error('Le PGN ne contient aucun coup à supprimer.');
    }

    moves.pop();


    const updatedPgn: string[] = [];
    for (let i = 0; i < moves.length; i++) {
      if (i % 2 === 0) {
        updatedPgn.push(`${Math.floor(i / 2) + 1}.`);
      }
      updatedPgn.push(moves[i]);
    }

    return updatedPgn.join(' ').trim();
  }

}