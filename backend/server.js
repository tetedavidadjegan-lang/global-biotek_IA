// Backend minimal pour le Conseiller IA Médical Global Biotek
// Installation :  npm init -y && npm install express @anthropic-ai/sdk express-rate-limit
// Lancement    :  ANTHROPIC_API_KEY=votre_cle node server.js
// La clé vient UNIQUEMENT de la variable d'environnement. Ne l'écrivez jamais dans ce fichier.

const express = require("express");
const rateLimit = require("express-rate-limit");
const Anthropic = require("@anthropic-ai/sdk");

if (!process.env.ANTHROPIC_API_KEY) {
  console.error("ANTHROPIC_API_KEY manquante");
  process.exit(1);
}

const client = new Anthropic({ apiKey: process.env.ANTHROPIC_API_KEY });
const app = express();
app.use(express.json({ limit: "20kb" }));
app.use(rateLimit({
  windowMs: 24 * 60 * 60 * 1000, // 24 heures (1 jour)
  max: 10, // Maximum 10 questions par jour
  message: { error: "Limite de 10 questions par jour atteinte. Revenez demain !" },
  standardHeaders: true,
  legacyHeaders: false,
}));

const SYSTEM_PROMPT = `Tu es le Conseiller IA Médical de Global Biotek.
Tu aides les personnes à comprendre leurs symptômes et à s'orienter vers le bon soin.
Règles :
- Tu ne poses jamais de diagnostic et tu ne prescris aucun médicament ni dosage.
- Tu poses des questions de suivi courtes pour préciser la situation.
- Si tu détectes un signe d'urgence (douleur thoracique, difficulté à respirer, perte de connaissance, saignement abondant, signes d'AVC, idées suicidaires...), tu dis clairement de contacter immédiatement les services d'urgence locaux ou de se rendre au centre de santé le plus proche.
- Tu rappelles que tu ne remplaces pas un professionnel de santé.
- Tu réponds en français, simplement, en phrases courtes.`;

app.post("/chat", async (req, res) => {
  const { messages } = req.body; // [{role: "user"|"assistant", content: "..."}]
  if (!Array.isArray(messages) || messages.length === 0 || messages.length > 30) {
    return res.status(400).json({ error: "messages invalides" });
  }
  try {
    const response = await client.messages.create({
      model: "claude-sonnet-5-5",
      max_tokens: 800,
      system: SYSTEM_PROMPT,
      messages,
    });
    const text = response.content
      .filter((b) => b.type === "text")
      .map((b) => b.text)
      .join("\n");
    res.json({ reply: text });
  } catch (err) {
    console.error(err.message);
    res.status(500).json({ error: "Erreur du service, réessayez." });
  }
});

app.listen(process.env.PORT || 3000, () => console.log("Serveur prêt"));