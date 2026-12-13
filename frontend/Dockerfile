# --- Étape 1 : build de l'application Angular ---
FROM node:22-alpine AS build

WORKDIR /app

# Dépendances installées d'après le lock, avant le code (cache Docker) ; la librairie de l'échiquier en fait partie
COPY package.json package-lock.json ./
COPY projects/ ./projects/
RUN npm ci

COPY . .
RUN npx ng build --configuration production

# --- Étape 2 : fichiers statiques servis par nginx, qui relaie aussi /api au backend ---
FROM nginx:1.28-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/chess-board /usr/share/nginx/html

EXPOSE 80
