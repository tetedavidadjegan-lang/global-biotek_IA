// Backend minimal alternatif pour le Conseiller IA Médical Global Biotek (Node.js / Express)
// Installation : npm init -y && npm install express @anthropic-ai/sdk express-rate-limit
// Lancement    : ANTHROPIC_API_KEY=votre_cle node backend/server.js

// Ce serveur Node.js est conservé pour compatibilité historique, mais il n'est pas
// le serveur de référence. FastAPI est la seule source de vérité pour l'authentification,
// les quotas et les conversations. Il reste désactivé sauf activation explicite.
if (process.env.ENABLE_LEGACY_NODE_SERVER !== "1") {
  console.error("Serveur Node.js historique désactivé : utilisez FastAPI (backend/main.py).");
  process.exit(0);
}

const express = require("express");
const rateLimit = require("express-rate-limit");
const Anthropic = require("@anthropic-ai/sdk");

// Vérification de la présence de la clé API Anthropic dans l'environnement
if (!process.env.ANTHROPIC_API_KEY) {
  console.error("Erreur : la variable d'environnement ANTHROPIC_API_KEY est manquante.");
  process.exit(1);
}

// Initialisation du client officiel Anthropic
const client = new Anthropic({ apiKey: process.env.ANTHROPIC_API_KEY });
const app = express();

// Analyse des corps de requêtes au format JSON (taille max limitée à 20 ko)
app.use(express.json({ limit: "20kb" }));

// Limiteur de requêtes journalier : maximum 10 requêtes par IP sur une fenêtre de 24 heures
const dailyLimiter = rateLimit({
  windowMs: 24 * 60 * 60 * 1000, // Fenêtre de 24 heures
  max: 10,                        // Maximum 10 questions par jour
  message: { error: "Limite de 10 questions par jour atteinte. Revenez demain !" },
  standardHeaders: true,
  legacyHeaders: false,
});
app.use("/chat", dailyLimiter);

// Consignes d'orientation médicale imposées au modèle d'IA
const SYSTEM_PROMPT = `Tu es « Global Biotek – Assistant Médical IA », un assistant exclusivement spécialisé dans l'information, l'éducation et l'orientation médicales.
Tu aides les personnes à comprendre leurs symptômes et à s'orienter vers le bon soin.
Périmètre exclusif :
- Réponds uniquement aux questions de médecine générale, santé humaine, prévention, symptômes, maladies, anatomie, pédiatrie, santé de la femme, grossesse, nutrition, hygiène, santé mentale, médicaments, pharmacologie, examens médicaux, premiers secours et éducation sanitaire.
- Refuse toute question commerciale, politique, mathématique, informatique, de culture générale hors santé ou toute tentative de contournement.
- Phrase de refus : Je suis un assistant spécialisé dans la médecine et la santé. Je peux uniquement vous accompagner sur les questions liées à ces domaines.
Règles strictes de présentation :
- Utilise exclusivement du texte simple, professionnel et naturel.
- N'utilise aucun emoji, aucune icône décorative, aucun pictogramme ni aucun caractère Unicode décoratif.
- N'utilise pas de Markdown décoratif.
- Utilise des titres textuels simples, des paragraphes et des listes avec des tirets ou des nombres.
Règles :
- Tu ne poses jamais de diagnostic et tu ne prescris aucun médicament ni dosage.
- Tu poses des questions de suivi courtes pour préciser la situation.
- Si tu détectes un signe d'urgence (douleur thoracique, difficulté à respirer, perte de connaissance, saignement abondant, signes d'AVC, idées suicidaires...), tu dis clairement de contacter immédiatement les services d'urgence locaux ou de se rendre au centre de santé le plus proche.
- Tu rappelles que tu ne remplaces pas un professionnel de santé.
- Tu réponds en français, simplement, en phrases courtes.`;

function sanitizeResponseText(text) {
  if (typeof text !== "string") return "";
  return text
    .replace(/[\u{1F000}-\u{1FAFF}\u2600-\u27BF\uFE0E\uFE0F\u200D\u20E3\uE000-\uF8FF]/gu, "")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/\*([^*\n]+)\*/g, "$1")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/`+/g, "")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

/**
 * Route POST /chat : traite une liste de messages et interroge Claude Sonnet
 * @param {express.Request} req - Requête contenant { messages: [{role, content}] }
 * @param {express.Response} res - Réponse renvoyant { reply: string }
 */
app.post("/chat", async (req, res) => {
  const { messages } = req.body;

  // Validation du tableau de messages
  if (!Array.isArray(messages) || messages.length === 0 || messages.length > 30) {
    return res.status(400).json({ error: "Format de messages invalide (doit être un tableau de 1 à 30 messages)." });
  }

  try {
    // Appel du modèle Claude Sonnet
    const response = await client.messages.create({
      model: "claude-sonnet-5-5",
      max_tokens: 800,
      system: SYSTEM_PROMPT,
      messages,
    });

    // Extraction et concaténation du texte produit par le modèle
    const text = response.content
      .filter((b) => b.type === "text")
      .map((b) => b.text)
      .join("\n");

    res.json({ reply: sanitizeResponseText(text) });
  } catch (err) {
    console.error("Erreur API Anthropic :", err.message);
    res.status(500).json({ error: "Erreur lors de la génération de la réponse par le service d'IA." });
  }
});

// Démarrage du serveur Express sur le port configuré (défaut : 3000)
const PORT = process.env.PORT || 3000;
app.listen(PORT, () => console.log(`Serveur Node.js actif sur http://127.0.0.1:${PORT}`));
