import { LOCALE_ID, importProvidersFrom } from '@angular/core';
import 'zone.js';
import { bootstrapApplication } from '@angular/platform-browser';
import { provideAnimations } from '@angular/platform-browser/animations';
import { provideHttpClient } from '@angular/common/http';
import { registerLocaleData } from '@angular/common';
import localeFr from '@angular/common/locales/fr';
import { NgxChessBoardModule } from 'ngx-chess-board';
import { MarkdownModule } from 'ngx-markdown';
import { ChessBoardComponent } from './app/chessboard/chessboard.component';

// Nombres affichés au format français (627 286 et non 627,286)
registerLocaleData(localeFr);

bootstrapApplication(ChessBoardComponent, {
  providers: [
    { provide: LOCALE_ID, useValue: 'fr' },
    provideHttpClient(),
    provideAnimations(),

    // Import des modules non-standalone
    importProvidersFrom(
      NgxChessBoardModule.forRoot(),
      MarkdownModule.forRoot(),
    )
  ]
}).catch(err => console.error(err));
