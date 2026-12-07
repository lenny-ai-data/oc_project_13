import { importProvidersFrom } from '@angular/core';
import 'zone.js';
import { bootstrapApplication } from '@angular/platform-browser';
import { provideAnimations } from '@angular/platform-browser/animations';
import { provideHttpClient } from '@angular/common/http';
import { NgxChessBoardModule } from 'ngx-chess-board';
import { MarkdownModule } from 'ngx-markdown';
import { ChessBoardComponent } from './app/chessboard/chessboard.component';

bootstrapApplication(ChessBoardComponent, {
  providers: [
    provideHttpClient(),
    provideAnimations(),

    // Import des modules non-standalone
    importProvidersFrom(
      NgxChessBoardModule.forRoot(),
      MarkdownModule.forRoot(),
    )
  ]
}).catch(err => console.error(err));
