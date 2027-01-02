"""
api_clients.py

This module centralizes all interactions with external APIs into dedicated classes.
It handles the construction of API requests, sending them, and processing the
responses, including robust error handling. This keeps the main pipeline logic
clean and focused on orchestration rather than API specifics.
"""
import requests
import time
import base64
import wave
import json
import logging
from functools import wraps
import re
import google.generativeai as genai
from google.generativeai.types import HarmCategory, HarmBlockThreshold
from google.api_core import exceptions as google_exceptions
from config import default_openai_model, OPENAI_API_BASE_URL, OPENAI_DEFAULT_MODEL

# Safely import Google Cloud libraries for Vertex AI
try:
    from google.cloud import aiplatform
    import vertexai
    from vertexai.generative_models import GenerativeModel
    from vertexai.preview.vision_models import ImageGenerationModel
except ImportError:
    logging.warning("Failed to import Google Cloud libraries. Vertex AI functionality will be disabled.")
    aiplatform = None
    vertexai = None
    ImageGenerationModel = None


# --- API Constants (As specified by user) ---
GEMINI_TEXT_MODEL = "gemini-flash-latest"
GEMINI_TTS_MODEL = "gemini-3.8-flash-tts"
WAVESPEED_POLL_URL = "https://api.wavespeed.ai/api/v3/predictions/{}/result"
WAVESPEED_BASE_ENDPOINT = "https://api.wavespeed.ai/api/v3/{}"
VEO_MODEL_ID = "gemini-omni-1.2-flash" # Current Gemini unified video model (standalone veo preview retired)
NANO_BANANA_IMAGE_MODEL = "gemini-3.1-flash-image" # Current Gemini native image generation model

# --- Style Profiles: Single source of truth for all content styles ---
STYLE_PROFILES = {
    "Podcast": {
        "script": "Craft an ultra-realistic, multi-layered dual-host podcast conversation. Utilize advanced conversational dynamics: interruptions, active listening ('mm-hmm', 'wow'), tangents, and callbacks. The dialogue must flow organically, balancing deep analytical insights with accessible humor and relatable analogies.",
        "tts": "(Speaking with authentic conversational cadence, utilizing natural pauses, micro-breaths, and varied intonation to simulate spontaneous unscripted thought)",
        "video": "Cinematic 4K podcast studio, professional multi-camera setup. Volumetric soft-box lighting, rich amber and teal color grading, shallow depth of field (f/1.8). High-end broadcast aesthetic, soundproof acoustic panels in the blurred background.",
        "image": "Ultra-realistic 8k architectural photography of a modern high-end podcast studio. Warm ambient lighting, professional condenser microphones, cinematic depth of field, hyper-detailed textures.",
        "research": "Uncover counter-narratives, deep-cut historical analogies, controversial expert opinions, and hidden connections that challenge conventional wisdom.",
    },
    "ASMR Video": {
        "script": "Compose a deeply immersive, sensory-rich script. Prioritize auditory and tactile descriptions over action. Sentences must be profoundly rhythmic, slow, and hypnotic. Utilize repetition and phonetic softness (sibilance) to trigger autonomic meridian responses (ASMR).",
        "tts": "(Whispering with extreme intimacy and softness. Enunciate every syllable with deliberate, glacial pacing. Employ intentional lip smacks and breathy pauses)",
        "video": "Hyper-macro 8K cinematography. Slow-motion 120fps. Exquisite focus on tactile textures (velvet, liquid, powder, wood grain). Dreamlike pastel color grading, volumetric golden hour lighting, hypnotic and fluid motion.",
        "image": "Award-winning macro photography. Razor-sharp subject focus with buttery smooth bokeh. Earth tones, soft diffused natural light, conveying absolute tranquility and stillness.",
        "research": "Identify highly specific sensory details, textural anomalies, and rhythmic acoustic properties relevant to the topic.",
    },
    "Documentary": {
        "script": "Adopt the gravitas of a BBC/HBO premium documentary. Structure the narrative with a cold open, historical contextualization, rising tension, and a profound philosophical conclusion. Interweave hard empirical data with emotionally resonant human-interest subplots.",
        "tts": "(Speaking with immense gravitas, profound resonance, and measured authority. Utilize strategic silence to let heavy statements linger)",
        "video": "Award-winning IMAX documentary cinematography. Sweeping anamorphic aerial drone shots, slow deliberate push-ins (Ken Burns effect), dramatic chiaroscuro lighting, desaturated gritty color palette (teal/orange bias).",
        "image": "Pulitzer-prize winning photojournalism aesthetic. High-contrast black-and-white or heavily desaturated cinematic color. Gritty realism, emotional depth, perfect rule-of-thirds composition.",
        "research": "Source primary empirical data, verified historical records, direct quotes from leading academics, and profound socio-economic impacts.",
    },
    "Story": {
        "script": "Construct a masterful narrative utilizing the Hero's Journey framework. Establish deep character motivations, escalating stakes, and visceral emotional beats. Employ 'show, don't tell' methodology through vivid environmental storytelling and sensory anchoring.",
        "tts": "(Speaking with dynamic theatrical range. Shift seamlessly between hushed tension during buildup and explosive energy during the climax)",
        "video": "Hollywood blockbuster cinematography (ARRI Alexa 65). Dramatic motivated lighting, dynamic camera blocking, lush stylized color grading (e.g., Cyberpunk neon, or Fantasy golden hour). Evocative and atmospheric.",
        "image": "Concept art by Craig Mullins or Greg Rutkowski. Epic scale, masterful digital painting techniques, dramatic lighting, intense emotional resonance, hyper-detailed foreground.",
        "research": "Extract the core dramatic conflict, identifying the specific 'inciting incident' and the human cost or emotional triumph at the center of the topic.",
    },
    "Kids Story": {
        "script": "Write a highly engaging, cognitively optimized script for young children (ages 4-8). Employ rhythmic rhyming structures, repetitive learning anchors, and highly visual, optimistic language. Structure around a clear, easily digestible moral lesson.",
        "tts": "(Speaking with hyper-animated, exuberant energy. Highly melodic intonation, exaggerated expressions of surprise and joy, crisp and slow articulation)",
        "video": "High-budget 3D animation (Pixar/Disney aesthetic). Vibrant, hyper-saturated primary colors. Bouncy, physics-defying fluid motion. Soft, plush textures, whimsical environments, and radiant volumetric lighting.",
        "image": "Premium 3D CGI render, Unreal Engine 5. Adorable, expressive character designs. Bright, cheerful lighting, pastel color palettes, magical atmosphere, highly detailed but soft edges.",
        "research": "Identify the foundational educational concepts (colors, numbers, simple ethics) embedded within the topic and translate them into playful analogies.",
    },
    "Horror Story": {
        "script": "Engineer a narrative of psychological terror. Utilize the 'slow burn' technique, dripping with existential dread. Focus on the uncanny valley, isolation, and sensory deprivation. Avoid jump-scares in favor of deeply unsettling, lingering descriptive horror.",
        "tts": "(Speaking with a hollow, breathy, and deeply sinister undertone. Erratic pacing, sudden drops to a whisper, conveying genuine terror and instability)",
        "video": "Found-footage or A24-style psychological horror cinematography. Extreme low-key lighting, heavy film grain, unsettling Dutch angles, claustrophobic framing. Sickly green/yellow color grading, deep crushing blacks.",
        "image": "Macabre fine-art photography (Beksinski or Giger inspired). Terrifying surrealism, liminal spaces, extreme shadows, muted desolate colors, evoking intense claustrophobia and paranoia.",
        "research": "Uncover the most disturbing, unsolved, or psychologically damaging historical facts, local folklore, or morbid scientific anomalies related to the topic.",
    },
    "Viral Video": {
        "script": "Optimize for maximum algorithmic retention (TikTok/Shorts). Deploy an aggressive pattern-interrupt hook in the first 3 seconds. Utilize rapid-fire delivery, relentless dopamine hits (curiosity gaps), and a high-stakes call-to-action.",
        "tts": "(Speaking with relentless, high-octane energy. Fast-paced, extremely punchy, zero dead air, projecting absolute confidence and urgency)",
        "video": "Hyper-kinetic social media editing style. Rapid snap-zooms, aggressive motion graphics, glowing neon text overlays, whip-pan transitions. Insanely high saturation and contrast.",
        "image": "Clickbait YouTube thumbnail aesthetic. Over-saturated colors, extreme close-ups of shocked expressions, glowing outlines, high-contrast dynamic angles designed for maximum CTR.",
        "research": "Identify the absolute most shocking, counter-intuitive, or controversial 'secret' regarding the topic that challenges common knowledge.",
    },
    "Product Ad": {
        "script": "Engineer a high-converting direct-response copywriting script. Utilize the AIDA framework (Attention, Interest, Desire, Action). Agitate a specific pain point intensely before introducing the product as the ultimate, exclusive paradigm shift.",
        "tts": "(Speaking with magnetic, authoritative sales charisma. Smooth, persuasive, confident, and inherently trustworthy)",
        "video": "Premium commercial cinematography (Apple/Nike aesthetic). Sleek minimalist backgrounds, macroscopic product beauty shots, buttery smooth slow-motion, elegant typography, pristine studio lighting.",
        "image": "High-end commercial product photography. Razor-sharp focus, infinite white or sleek dark backgrounds, dramatic edge lighting, emphasizing premium build quality and luxury.",
        "research": "Determine the core buyer psychology, specific pain points, and the ultimate unique value proposition (UVP) that destroys competitors.",
    },
    "Tech News Short": {
        "script": "Solo tech journalist delivering a punchy, high-retention 45-second breaking tech breakdown. Open with a shocking concrete fact, explain what changed, prove it with real numbers, and close with a sharp takeaway. Single narrator only, never a dialogue.",
        "tts": "(Crisp, energetic, authoritative modern tech creator voice with tight pacing)",
        "video": "Modern Apple-keynote and documentary tech cinematography. Clean dark workspaces, macro silicon wafers, glowing code screens, server racks, sleek laptops, shallow depth of field.",
        "image": "Ultra-sharp editorial tech photography, dramatic rim lighting, sleek dark glass and metallic accents, realistic lens bokeh.",
        "research": "Find concrete breaking numbers, company names, benchmarks, and why developers or consumers care right now.",
    },
    "Scary Story": {
        "script": "Solo narrator telling a gripping, atmospheric true-creepypasta or psychological thriller story with eerie sensory details and a chilling twist. Single narrator only.",
        "tts": "(Low, suspenseful, intimate storytelling voice with deliberate tension)",
        "video": "Atmospheric A24 horror cinematography, misty dark woods, flickering streetlights, dim hallways, moody shadows.",
        "image": "Moody cinematic horror still, deep shadows, volumetric fog, subtle film grain, unsettling realism.",
        "research": "Find eerie real-world details, unsettling coincidences, and atmospheric settings.",
    },
    "Motivation / Hustle": {
        "script": "Solo high-impact narrator delivering a raw, contrarian mindset shift backed by real grit and concrete action. Short punchy sentences. Single narrator only.",
        "tts": "(Deep, grounded, passionate mentor voice with conviction and rhythm)",
        "video": "Cinematic sunrise cityscapes, lone athletes training at dawn, focused founders working late, dramatic golden-hour lighting.",
        "image": "High-contrast cinematic editorial portrait and urban sunrise photography, warm gold and deep shadow tones.",
        "research": "Find real-world discipline stories, turnaround stats, and actionable mindset frameworks.",
    },
    "Historical Deep Dive": {
        "script": "Solo documentary historian narrating a pivotal, lesser-known turning point in history with vivid sensory detail and modern relevance. Single narrator only.",
        "tts": "(Authoritative, resonant documentary narrator with measured cinematic cadence)",
        "video": "Museum-grade historical documentary footage, ancient stone architecture, weathered maps, dramatic overcast skies.",
        "image": "Painterly historical realism, rich chiaroscuro lighting, museum-quality archival texture.",
        "research": "Find verified dates, primary figures, hidden rivalries, and lasting historical consequences.",
    },
    "Product Promo": {
        "script": "Solo commercial narrator presenting a crisp problem-solution-proof-CTA product showcase with Apple-grade clarity. Single narrator only.",
        "tts": "(Polished, confident commercial narrator with warm modern clarity)",
        "video": "Sleek studio product macro shots, smooth orbital camera moves, minimalist dark and bright studio lighting.",
        "image": "Studio commercial product photography, razor-sharp focus, clean specular highlights, luxury minimalist framing.",
        "research": "Identify the exact customer pain point, standout product features, and measurable benefit.",
    },
}

def get_style_profile(content_style: str) -> dict:
    """Returns the style profile for the given content style, falling back to Documentary."""
    return STYLE_PROFILES.get(content_style, STYLE_PROFILES["Documentary"])





def handle_api_errors(func):
    """A decorator to catch and handle common API errors, with automatic rate-limit retries."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        max_retries = 5
        for attempt in range(max_retries):
            try:
                return func(*args, **kwargs)
            except google_exceptions.ResourceExhausted as e:
                error_str = str(e.message) if hasattr(e, "message") else str(e)
                match = re.search(r"Please retry in ([0-9.]+)s", error_str)
                if match and attempt < max_retries - 1:
                    wait_time = float(match.group(1)) + 1.5
                    logging.warning(f"⏳ Rate limited by Google API. Auto-waiting {wait_time:.1f}s before retry ({attempt+1}/{max_retries})...")
                    time.sleep(wait_time)
                    continue
                elif "aiplatform.googleapis.com" in error_str:
                    error_message = f"Vertex AI Quota Exceeded: {error_str}. Ensure your project region is set correctly in settings."
                else:
                    error_message = f"Gemini API Quota Exceeded: {error_str}. Please check your usage or billing plan."
                logging.error(error_message, exc_info=True)
                raise RuntimeError(error_message) from e
            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 429 and attempt < max_retries - 1:
                    wait_time = 30 * (attempt + 1)
                    logging.warning(f"⏳ HTTP 429 Rate Limit. Auto-waiting {wait_time}s before retry ({attempt+1}/{max_retries})...")
                    time.sleep(wait_time)
                    continue
                elif e.response.status_code == 429:
                    error_message = "API rate limit heavily exceeded. Please wait manually and try again."
                    logging.error(error_message, exc_info=True)
                    raise RuntimeError(error_message) from e
                raise
    return wrapper

class NewsApiClient:
    """Client for interacting with the NewsAPI."""
    def __init__(self, api_key):
        self.api_key = api_key
        self.base_url = "https://newsapi.org/v2/everything"

    def get_news(self, topic: str) -> str:
        if not self.api_key:
            logging.warning("News API key is not configured. Skipping news gathering.")
            return ""
        try:
            params = {'q': topic, 'apiKey': self.api_key}
            response = requests.get(self.base_url, params=params, timeout=15)
            response.raise_for_status()
            articles = response.json().get('articles', [])
            if articles:
                formatted_news = "\n\n--- Recent News Articles ---\n"
                for i, article in enumerate(articles[:3]):
                    formatted_news += f"Article {i+1}: {article.get('title', '')}\n"
                    formatted_news += f"   - {article.get('description', '')}\n"
                return formatted_news
            return ""
        except Exception as e:
            logging.error(f"Could not retrieve news from NewsAPI: {e}")
            return ""

class GoogleClient:
    """Client for all Google Generative AI interactions, now acting as a Unified Text Orchestrator."""
    def __init__(self, config):
        self.config = config
        self.api_key = config.get("GEMINI_API_KEY")
        if not self.api_key:
            logging.warning("Google API key is missing. Ensure Ollama or WaveSpeed is selected for text generation.")
        else:
            genai.configure(api_key=self.api_key)
            self.safety_settings = {
                HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_NONE,
            }
            self.text_model = genai.GenerativeModel(GEMINI_TEXT_MODEL, safety_settings=self.safety_settings)

    def _generate_text(self, prompt: str, as_json=False) -> str:
        """Dynamically routes text generation to Gemini, WaveSpeed, or Ollama."""
        engine = self.config.get("TEXT_ENGINE", "Gemini API")
        
        if engine == "Ollama":
            base_url = self.config.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip('/')
            model = self.config.get("OLLAMA_MODEL", "llama3")
            payload = {"model": model, "prompt": prompt, "stream": False}
            if as_json: payload["format"] = "json"
            logging.info(f"Sending prompt to local Ollama ({model})...")
            try:
                resp = requests.post(f"{base_url}/api/generate", json=payload, timeout=300)
                resp.raise_for_status()
                return resp.json().get("response", "")
            except requests.exceptions.RequestException as e:
                raise RuntimeError(f"Ollama local generation failed: {e}")
                
        elif engine == "OpenAI":
            api_key = self.config.get("OPENAI_API_KEY", "")
            if not api_key:
                raise ValueError("OpenAI API key is missing. Add OPENAI_API_KEY in Settings.")
            base_url = self.config.get("OPENAI_BASE_URL", OPENAI_API_BASE_URL).rstrip("/")
            model_id = self.config.get("OPENAI_MODEL", default_openai_model(base_url))
            o_payload = {
                "model": model_id,
                "messages": [{"role": "user", "content": prompt + ("\n\nRespond ONLY with valid JSON." if as_json else "")}],
            }
            if base_url == OPENAI_API_BASE_URL and model_id == OPENAI_DEFAULT_MODEL:
                o_payload["reasoning_effort"] = "none"
            if as_json:
                o_payload["response_format"] = {"type": "json_object"}
            logging.info(f"Generating text via OpenAI ({model_id})...")
            or_resp = requests.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=o_payload,
                timeout=90,
            )
            or_resp.raise_for_status()
            return or_resp.json()["choices"][0]["message"]["content"]
        elif engine == "Groq":
            groq_key = self.config.get("GROQ_API_KEY", "")
            if not groq_key:
                raise ValueError("Groq API key is missing. Add GROQ_API_KEY in Settings.")
            groq_model = self.config.get("GROQ_MODEL", "openai/gpt-oss-120b")
            if groq_model == "llama-3.3-70b-versatile":
                groq_model = "openai/gpt-oss-120b"
            g_payload = {
                "model": groq_model,
                "messages": [{"role": "user", "content": prompt + ("\n\nRespond ONLY with valid JSON." if as_json else "")}],
            }
            if as_json:
                g_payload["response_format"] = {"type": "json_object"}
            logging.info(f"Generating text via Groq ({groq_model})...")
            gr = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                json=g_payload,
                timeout=60,
            )
            gr.raise_for_status()
            return gr.json()["choices"][0]["message"]["content"]
        elif engine == "WaveSpeed AI":
            api_key = self.config.get("WAVESPEED_API_KEY") or self.config.get("WAVESPEED_AI_KEY")
            if not api_key: raise ValueError("WaveSpeed AI key is missing for Text Engine.")
            
            model_id = self.config.get("WAVESPEED_TEXT_MODEL", "meta-llama/llama-3.3-70b-instruct")
            headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
            
            # Using the proper OpenAI-compatible Chat Completions API as per WaveSpeed docs
            submit_url = "https://llm.wavespeed.ai/v1/chat/completions"
            payload = {
                "model": model_id,
                "messages": [{"role": "user", "content": prompt}],
            }
            if as_json:
                payload["response_format"] = {"type": "json_object"}
                payload["messages"][0]["content"] = prompt + "\n\nRespond ONLY with valid JSON."
                
            logging.info(f"Generating text via WaveSpeed LLM ({model_id}) using v1/chat/completions...")
            try:
                response = requests.post(submit_url, headers=headers, json=payload, timeout=60)
                response.raise_for_status()
                response_json = response.json()
                text = response_json.get("choices", [{}])[0].get("message", {}).get("content", "")
                if not text:
                    raise RuntimeError(f"WaveSpeed LLM returned empty content. Response: {response.text}")
                return text
            except requests.exceptions.HTTPError as e:
                status_code = e.response.status_code if e.response is not None else 'N/A'
                body = e.response.text if e.response is not None else str(e)
                raise RuntimeError(f"WaveSpeed LLM request failed (HTTP {status_code}). Check your API key and model name '{model_id}'. Details: {body}")
            except Exception as e:
                raise RuntimeError(f"WaveSpeed text generation failed: {e}")
                    
        else: # Gemini API (with automatic instant failover to Groq Free / ModelGateway on 429/503)
            def _call_groq_fallback(reason: str) -> str:
                groq_key = self.config.get("GROQ_API_KEY")
                if not groq_key:
                    raise RuntimeError(reason)
                groq_model = self.config.get("GROQ_MODEL", "openai/gpt-oss-120b")
                if groq_model == "llama-3.3-70b-versatile":
                    groq_model = "openai/gpt-oss-120b"
                logging.warning(f"⚡ Gemini unavailable ({reason}) — failing over to Groq Free ({groq_model})...")
                candidates = [groq_model] + [m for m in ("openai/gpt-oss-120b", "qwen/qwen3.8-27b") if m != groq_model]
                last_err = None
                for cand in candidates:
                    try:
                        g_payload = {
                            "model": cand,
                            "messages": [{"role": "user", "content": prompt + ("\n\nRespond ONLY with valid JSON." if as_json else "")}],
                        }
                        if as_json:
                            g_payload["response_format"] = {"type": "json_object"}
                        gr = requests.post(
                            "https://api.groq.com/openai/v1/chat/completions",
                            headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                            json=g_payload,
                            timeout=60,
                        )
                        gr.raise_for_status()
                        return gr.json()["choices"][0]["message"]["content"]
                    except Exception as ge:
                        last_err = ge
                raise RuntimeError(f"Groq failover failed across {candidates}: {last_err}")

            if not hasattr(self, 'text_model'):
                return _call_groq_fallback("Gemini key not configured")
            try:
                kwargs = {}
                if as_json: kwargs["generation_config"] = {"response_mime_type": "application/json"}
                response = self.text_model.generate_content(prompt, **kwargs)
                return response.text
            except Exception as gem_err:
                if self.config.get("GROQ_API_KEY"):
                    return _call_groq_fallback(str(gem_err)[:140])
                raise

    @handle_api_errors
    def deep_research(self, topic: str, language: str, news_client: NewsApiClient) -> str:
        logging.info(f"Conducting live trending deep research for '{topic}'...")
        external_data = news_client.get_news(topic)
        # Always pull free live trending headlines (Google News RSS + Wikipedia + HackerNews)
        live_trends_block = ""
        try:
            from server.core.web_grounding import fetch_live_research_context
            live_ctx = fetch_live_research_context(topic)
            if live_ctx.get("grounded") and live_ctx.get("context_text"):
                live_trends_block = f"\n\n--- LIVE TRENDING WEB SOURCES ---\n{live_ctx['context_text']}\n"
                logging.info(f"Grounded research with {len(live_ctx.get('citations', []))} live trending sources.")
        except Exception as e:
            logging.debug(f"Live web grounding skipped: {e}")

        language_instruction = ""
        if language and language.lower() == 'urdu':
            language_instruction = "All output text must be written in Roman Urdu."
        elif language:
            language_instruction = f"All output text must be written in {language}."

        engine = self.config.get("TEXT_ENGINE", "Gemini API")
        preset = self.config.get("QUICK_PRESET") or self.config.get("CONTENT_STYLE", "Documentary")
        
        prompt = (
            f"You are an investigative producer researching a trending '{preset}' story on: '{topic}'. "
            f"Focus on what is TRENDING RIGHT NOW — real breakthroughs, concrete numbers, surprising facts, and stakes.\n"
            f"{live_trends_block}{external_data}\n"
            "Write a dense, factual, up-to-the-minute research brief covering: "
            "1) The biggest hook/breakthrough happening now, 2) Concrete numbers/names/proof, "
            "3) The surprising twist or controversy, and 4) What happens next. "
            f"No fluff. {language_instruction}"
        )
        
        if engine == "Gemini API":
            logging.info("Using Gemini native Google Search for single-pass research...")
            api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_TEXT_MODEL}:generateContent?key={self.api_key}"
            payload = {"contents": [{"parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]}
            try:
                response = requests.post(api_url, json=payload, timeout=120)
                response.raise_for_status()
                response_json = response.json()
                summary = response_json.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text")
                if not summary: raise ValueError("No text content found in Gemini research.")
                return summary
            except requests.exceptions.HTTPError as http_err:
                if self.config.get("GROQ_API_KEY"):
                    logging.warning(f"⚡ Gemini Search Research returned HTTP {http_err.response.status_code if http_err.response is not None else '?'} — failing over to Groq Free...")
                    return self._generate_text(prompt)
                raise # Let the @handle_api_errors wrapper manage retries
            except Exception as e:
                logging.error(f"Failed during Research: {e}")
                raise RuntimeError(f"Failed research: {e}")
        else:
            logging.info("Using non-Gemini engine for research. Relying on NewsAPI context.")
            return self._generate_text(prompt)

    @handle_api_errors
    def generate_seo_metadata(self, topic: str, script: str) -> dict:
        logging.info("Generating expert SEO metadata from final script...")
        prompt = f"""
        Act as a world-class YouTube SEO strategist. Your task is to generate a complete, optimized metadata package for a video based on its final script.
        CRITICAL INSTRUCTIONS:
        1.  **Title:** Create a title that is keyword-rich at the beginning, creates intrigue, uses power words/numbers, and is under 70 characters.
        2.  **Description:** Write a 3-paragraph description. The first sentence must be a captivating hook with the main keywords. The rest should summarize the key points discussed in the script.
        3.  **Tags:** Generate 10-15 comma-separated tags, mixing broad and specific (long-tail) keywords. The first tag must be the main keyword.
        4.  **Output Format:** Your response MUST be a single, valid JSON object and nothing else. Do not include intros, explanations, or code blocks.
            -   JSON must have keys: "title", "description", "tags".
            -   **DO NOT** include timestamps in this output.
        **VIDEO TOPIC:** {topic}
        **FULL SCRIPT (for context):**
        ```
        {script}
        ```
        Generate the complete JSON metadata package now.
        """
        response_text = self._generate_text(prompt, as_json=True)
        
        try:
            return json.loads(response_text)
        except json.JSONDecodeError:
            logging.warning("Initial JSON parsing failed for SEO. Attempting to extract and clean.")
            try:
                text = response_text
                json_match = re.search(r'\{.*\}', text, re.DOTALL)
                if json_match:
                    return json.loads(json_match.group(0))
                else:
                    raise ValueError("No JSON object found in the SEO response.")
            except (json.JSONDecodeError, ValueError) as e:
                logging.error(f"Failed to decode JSON for SEO after fallback: {e}")
                return {"title": topic, "description": "Failed to generate description.", "tags": topic.replace(" ", ",")}

    @handle_api_errors
    def generate_podcast_script(self, topic: str, research: str, config: dict) -> str:
        logging.info("Generating script with style-aware TTS vocal instructions...")

        content_style = config.get("CONTENT_STYLE", "Podcast")
        is_podcast_mode = (content_style == "Podcast")
        podcast_sub_style = config.get("PODCAST_STYLE", "Informative News")
        script_length = config.get("SCRIPT_LENGTH", "Medium (~5 minutes)")
        story_arc = config.get("STORY_ARC", "None")

        # Pull style profile — single source of truth
        profile = get_style_profile(content_style)
        tts_instruction = profile["tts"]
        script_instruction = profile["script"]

        # For Podcast mode, allow podcast sub-style to further refine the tone
        podcast_sub_style_map = {
            "Informative News": "Adopt a balanced journalistic tone. Focus on clarity and factual accuracy.",
            "Comedy / Entertaining": "Inject humor, witty banter, and playful disagreements.",
            "Educational / Explainer": "Break down complex topics simply. Use analogies and examples.",
            "Motivational / Inspiring": "Use powerful uplifting language. Build towards an inspiring conclusion.",
            "Casual Conversational": "Create a relaxed, friends-chatting vibe with natural dialogue.",
            "Serious Debate": "Construct a structured argument with clear points and counterpoints.",
        }
        if is_podcast_mode:
            sub_instruction = podcast_sub_style_map.get(podcast_sub_style, script_instruction)
            script_instruction = f"{script_instruction} Sub-style: {sub_instruction}"

        language_instruction = "The entire script must be in English."
        if config.get("LANGUAGE_ENABLED", False):
            language = config.get("PODCAST_LANGUAGE", "English")
            if language.lower() == 'urdu': language_instruction = "The entire script must be in Roman Urdu."
            else: language_instruction = f"The entire script must be in {language}."

        word_limits = {
            "Micro (< 1 minute)": "STRICTLY under 125 words in total (around 45 seconds of speech)",
            "Short (~1 min)": "STRICTLY under 135 words in total (around 50 seconds of speech)",
            "Short (~1 minute)": "STRICTLY under 135 words in total (around 50 seconds of speech)",
            "Short (~2 minutes)": "STRICTLY between 250 to 300 words in total (around 2 minutes of speech)",
            "Medium (~5 minutes)": "STRICTLY between 700 to 800 words in total (around 5 minutes of speech)",
            "Long (~10 minutes)": "STRICTLY between 1400 to 1500 words in total (around 10 minutes of speech)"
        }
        target_words = word_limits.get(script_length, "STRICTLY between 700 to 800 words in total")
        length_instruction = f"CRITICAL REQUIREMENT: The total word count MUST be {target_words}. Do not exceed this limit under any circumstances."
        story_arc_prompt = f"Structure the script to follow the '{story_arc}' narrative arc." if story_arc != "None" else ""

        if is_podcast_mode:
            logging.info("Generating DUAL-SPEAKER script for Podcast mode.")
            host, guest = config.get("HOST_NAME", "Alex"), config.get("GUEST_NAME", "Maya")
            host_persona = config.get("HOST_PERSONA", "")
            guest_persona = config.get("GUEST_PERSONA", "")
            sub_count = config.get("SUBSCRIBE_COUNT", 3)
            sub_message = config.get("SUBSCRIBE_MESSAGE", "").replace("{channel}", config.get("CHANNEL_NAME", "My AI Channel"))
            placement_instruction = (f"Insert about {sub_count} reminders randomly in the host's dialogue." if config.get("SUBSCRIBE_RANDOM") else f"Insert exactly {sub_count} reminders evenly spaced.")

            prompt = f"""
You are an expert scriptwriter. Create an engaging dual-host podcast script.

**CONTENT STYLE:** {content_style}
**STYLE INSTRUCTION:** {script_instruction}
**TOPIC:** {topic}

**HOSTS:**
- Host ({host}): {host_persona}
- Guest ({guest}): {guest_persona}

**DIALOGUE RULES (CRITICAL):**
- Simulate a real unscripted conversation. Use natural fillers ("Right," "Wow," "So...").
- Keep speaking turns short (2-3 sentences). The host must REACT to the guest.
- VOCAL TONE: The overall vocal style should be: {tts_instruction}. Add brief, varied acting notes in parentheses occasionally (e.g., (Laughs), (Surprised), (Thoughtful)). Do NOT repeat the same direction on every line.

**STRUCTURE:** Cold Open/Hook → Introduction → Main Discussion → Conclusion → Outro

**ENGAGEMENT:** Insert this message {sub_count} times: "{sub_message}". {placement_instruction}

**FORMATTING:** EVERY line must start with `{host}:` or `{guest}:`.
- {language_instruction}
- {length_instruction}
- {story_arc_prompt}

**RESEARCH:**
```
{research}
```
Generate the complete script now.
"""
        else:
            preset_name = config.get("QUICK_PRESET") or content_style
            logging.info(f"Generating FILM-DIRECTOR script for '{preset_name}' ({content_style})...")
            narrator_persona = config.get("HOST_PERSONA", "")

            director_blueprints = {
                "Tech News Short": (
                    "BEAT 1 (0-3s HOOK): Open with a shocking concrete fact, dollar figure, or bold shift in the first 7 words. "
                    "BEAT 2 (CATCH): Explain what just changed and why big tech is reacting. "
                    "BEAT 3 (PROOF): Drop 1-2 real numbers, names, or benchmarks from the research. "
                    "BEAT 4 (PAYOFF): End with a razor-sharp takeaway that makes viewers replay or comment."
                ),
                "Scary Story": (
                    "BEAT 1 (0-3s HOOK): Drop the viewer straight into an eerie, vivid moment with sensory tension. "
                    "BEAT 2 (ESCALATION): Build creeping dread with short, suspenseful beats and concrete details. "
                    "BEAT 3 (TWIST): Reveal the chilling truth no one saw coming. "
                    "BEAT 4 (LINGER): End on a haunting final line that sticks in the viewer's head."
                ),
                "Motivation / Hustle": (
                    "BEAT 1 (0-3s HOOK): Open with a bold contrarian truth that calls out a common excuse. "
                    "BEAT 2 (MIRROR): Describe the exact struggle in raw, relatable human terms. "
                    "BEAT 3 (REFRAME): Deliver the decisive mindset shift with a real example. "
                    "BEAT 4 (CHARGE): Close with a short, unforgettable call to action."
                ),
                "Historical Deep Dive": (
                    "BEAT 1 (0-3s HOOK): Place the viewer inside a pivotal split-second of history. "
                    "BEAT 2 (STAKES): Reveal the hidden rivalry, danger, or secret behind the event. "
                    "BEAT 3 (TURNING POINT): Show the unexpected decision that changed everything. "
                    "BEAT 4 (LEGACY): Connect it sharply to why it still shapes our world today."
                ),
                "Product Promo": (
                    "BEAT 1 (0-3s HOOK): Call out the exact frustration costing viewers time or money. "
                    "BEAT 2 (REVEAL): Introduce the solution cleanly with vivid visual clarity. "
                    "BEAT 3 (PROOF): Highlight 2-3 standout benefits in punchy rhythm. "
                    "BEAT 4 (CTA): Close with a confident, natural next step."
                ),
            }
            blueprint = director_blueprints.get(
                preset_name,
                "BEAT 1 (0-3s HOOK): Instant curiosity gap or bold claim. "
                "BEAT 2 (SETUP): Clear stakes and context. "
                "BEAT 3 (TWIST/PROOF): Concrete facts and vivid examples. "
                "BEAT 4 (PAYOFF): Memorable closing insight."
            )

            prompt = f"""
You are an award-winning filmmaker and viral documentary scriptwriter crafting a '{preset_name}' ({content_style}) narration.

**TOPIC:** {topic}
**STYLE DIRECTION:** {script_instruction}
**NARRATOR PERSONA:** {narrator_persona}

**FILM-DIRECTOR NARRATIVE STRUCTURE:**
{blueprint}

**STRICT SPOKEN-WORD RULES (CRITICAL):**
- Write as a SINGLE solo narrator speaking directly to the viewer — NEVER write a two-person conversation, back-and-forth banter, or Q&A dialogue.
- Write ONLY the exact words to be spoken aloud.
- NEVER write stage directions, parenthetical cues like (Fast-paced) or (Whispering), brackets like [HOOK], speaker labels, or markdown headings.
- Never open with clichés like "Hey guys", "Welcome back", or "In today's fast-paced world".
- Use short, vivid, conversational sentences (8 to 14 words each) so every sentence pairs naturally with a fresh visual cut.
- Anchor claims in real facts, names, and numbers from the research below.
- {language_instruction}
- {length_instruction}
- {story_arc_prompt}

**TRENDING RESEARCH BRIEF:**
```
{research}
```
Write the pure spoken narration script now:
"""

        return self._generate_text(prompt)


    @handle_api_errors
    def generate_image_prompt_for_segment(self, content_style: str, topic: str, script_segment: str, style_guide: str = "") -> str:
        logging.info(f"Generating image prompt for segment based on style: '{content_style}'...")
        profile = get_style_profile(content_style)
        image_style = profile["image"]
        extra = f" Additional style notes: {style_guide}" if style_guide and style_guide.strip() else ""
        refinement_prompt = (
            f"You are an expert prompt engineer for an AI image generator. "
            f"Generate a single concise visual prompt (under 60 words) for this scene:\n"
            f"Topic: {topic}\n"
            f"Script segment: '{script_segment}'\n"
            f"Visual style MUST match this aesthetic: {image_style}{extra}\n"
            f"IMPORTANT: If characters are in the scene, explicitly describe dynamic human poses and gestures (e.g., pointing at camera, looking shocked, gesturing with hands, leaning thoughtfully). Avoid stiff standing poses.\n"
            "Output ONLY the final image prompt, nothing else."
        )
        return self._generate_text(refinement_prompt).strip().replace('"', '')

    @handle_api_errors
    def generate_image_prompts_batch(self, content_style: str, topic: str, script_segments: list, style_guide: str = "") -> list:
        logging.info(f"Batch generating {len(script_segments)} literal storyboard prompts in a single API call...")
        segments_json = json.dumps(script_segments)

        prompt = (
            f"You are a film director creating a literal, frame-by-frame visual storyboard for a '{content_style}' video about '{topic}'.\n"
            f"Below is a JSON array of {len(script_segments)} spoken narration lines in order.\n"
            f"For EACH line, write ONE ultra-specific, concrete visual scene description (STRICTLY 12 to 20 words, under 120 characters) "
            f"that depicts the EXACT physical subject, object, place, or action spoken in that line.\n"
            f"CRITICAL RULES:\n"
            f"1. Put the LITERAL main visual subject FIRST (e.g. 'Close-up of glowing RTX graphics card inside open dark PC case', "
            f"'Stack of crisp hundred-dollar bills burning on dark desk', 'Alarm clock glowing 5:00 AM on bedside table in dark bedroom').\n"
            f"2. NEVER write generic filler like 'person looking shocked', 'pointing at camera', 'vertical 9:16', '8k', or 'no text'.\n"
            f"3. Every consecutive shot must show a DIFFERENT camera angle or visual subject matching its exact spoken line.\n"
            f"4. Return ONLY valid JSON: {{\"prompts\": [\"shot 1\", \"shot 2\", ...]}} with EXACTLY {len(script_segments)} strings.\n\n"
            f"Spoken lines:\n{segments_json}"
        )

        response_text = self._generate_text(prompt, as_json=True)
        try:
            parsed = json.loads(response_text)
            if isinstance(parsed, dict):
                prompts = parsed.get("prompts") or parsed.get("scenes") or next((v for v in parsed.values() if isinstance(v, list)), [])
            elif isinstance(parsed, list):
                prompts = parsed
            else:
                raise ValueError("Expected JSON object with 'prompts' list.")
            clean = [str(p).strip().strip('"') for p in prompts if str(p).strip()]
            while len(clean) < len(script_segments):
                seg = script_segments[len(clean)]
                clean.append(f"Cinematic close-up illustrating: {seg[:80]}")
            return clean[:len(script_segments)]
        except Exception as e:
            logging.error(f"Failed to decode batch JSON prompts: {e}")
            return [f"Cinematic close-up illustrating: {seg[:80]}" for seg in script_segments]


    @handle_api_errors
    def generate_thumbnail_prompts(self, topic: str, title_text: str) -> dict:
        logging.info("Generating dynamic prompts for split-screen thumbnail...")
        prompt = f"""
        Act as a viral YouTube thumbnail designer. Generate two separate image prompts for a split-screen thumbnail.
        The left side is a photorealistic, emotional character relevant to the topic. The right side is a graphic design with the video title.
        VIDEO TOPIC: {topic}
        VIDEO TITLE: {title_text}
        Your entire response MUST be a single, valid JSON object with two keys: "character_prompt" and "text_prompt".
        """
        response_text = self._generate_text(prompt, as_json=True)
        try:
            return json.loads(response_text)
        except json.JSONDecodeError:
            logging.error(f"Failed to decode JSON for thumbnail prompts. Raw response: {response_text}")
            return {
                "character_prompt": f"A photorealistic, cinematic close-up of a person looking shocked and amazed, reacting to the topic of '{topic}'.",
                "text_prompt": f"A graphic design for a YouTube thumbnail title card. A dark blue background with the text '{title_text}' in large, bold, yellow and white font."
            }
    
    @handle_api_errors
    def generate_chapter_titles(self, script: str) -> list:
        logging.info("Identifying logical chapter titles from script...")
        prompt = f"""
        You are a video editor. Read the following podcast script. Your task is to identify 5-10 main logical chapters or topic shifts in the conversation.
        The first chapter MUST be "Intro".
        Return ONLY a valid JSON list of strings and nothing else. Do not add explanations.
        Example: ["Intro", "The Early Days", "A Surprising Discovery", "Conclusion"]
        --- SCRIPT ---
        {script}
        --- END SCRIPT ---
        Generate the JSON list of chapter titles now.
        """
        response_text = self._generate_text(prompt, as_json=True)
        try:
            text = response_text.strip().replace("```json", "").replace("```", "")
            return json.loads(text)
        except (json.JSONDecodeError, AttributeError):
            logging.error(f"Failed to parse chapter titles JSON. Raw: {response_text}")
            return ["Intro"]

    @handle_api_errors
    def gemini_nanobanana_image(self, prompt: str, output_path: str):
        logging.info(f"Generating image with Gemini API (gemini-2.5-flash-image-preview): '{prompt}'")
        model = genai.GenerativeModel(NANO_BANANA_IMAGE_MODEL, safety_settings=self.safety_settings)
        response = model.generate_content(prompt)
        
        image_part = response.candidates[0].content.parts[0]
        if "image" not in image_part.mime_type:
            raise RuntimeError(f"API did not return an image. It may have returned text instead: {response.text}")
        
        image_data = image_part.inline_data.data
        with open(output_path, "wb") as f: 
            f.write(base64.b64decode(image_data))
        logging.info(f"Image successfully saved to {output_path}")

    @handle_api_errors
    def vertex_nanobanana_image(self, prompt: str, output_path: str):
        if not vertexai or not ImageGenerationModel:
            raise RuntimeError("Vertex AI libraries not installed correctly.")
        
        logging.info(f"Generating image with Vertex AI (Imagen 3): '{prompt}'")
        vertexai.init()
        model = ImageGenerationModel.from_pretrained("imagen-3.0-generate-002")
        response = model.generate_images(prompt=prompt, number_of_images=1, aspect_ratio="16:9")
        response[0].save(location=output_path, include_generation_parameters=True)
        logging.info(f"Vertex AI image successfully saved to {output_path}")

    @handle_api_errors
    def fact_check_script(self, script: str, language: str) -> str:
        logging.info("Fact-checking script...")
        language_instruction = "Your entire response must be in English."
        if language and language.lower() == 'urdu': language_instruction = "Your entire response must be in Roman Urdu."
        elif language: language_instruction = f"Your entire response must be in {language}."
        prompt = f"Review the script for factual accuracy. List issues and suggest corrections.\n{language_instruction}\n\nScript:\n{script}"
        return self._generate_text(prompt)

    @handle_api_errors
    def revise_script(self, script: str, fact_check_results: str) -> str:
        logging.info("Revising script based on fact-check...")
        prompt = f"Revise the script based on the fact-check. Output only the revised script.\n\nFact-Check:\n{fact_check_results}\n\nOriginal Script:\n{script}"
        return self._generate_text(prompt)

    @handle_api_errors
    def generate_tts(self, script: str, output_path: str, tts_config: dict):
        logging.info("Generating audio with real Gemini TTS...")
        
        script_for_api = script.split('Text :')[-1].strip() if 'Text :' in script else script
        
        api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_TTS_MODEL}:generateContent?key={self.api_key}"
        
        is_podcast_mode = tts_config.get("CONTENT_STYLE") == "Podcast"
        host_name = tts_config.get("HOST_NAME", "Alex")
        guest_name = tts_config.get("GUEST_NAME", "Maya")
        
        is_multi_speaker_script = is_podcast_mode and f"{host_name}:" in script_for_api and f"{guest_name}:" in script_for_api
        if is_multi_speaker_script:
            logging.info("Multi-speaker script detected. Forcing multi-speaker TTS mode.")
        else:
            logging.info("Single-speaker script detected. Using single voice.")

        CHUNK_SIZE_LIMIT = 4500
        script_lines = script_for_api.split('\n')
        script_chunks = []
        current_chunk = ""

        for line in script_lines:
            if len(current_chunk) + len(line) + 1 > CHUNK_SIZE_LIMIT:
                if current_chunk: script_chunks.append(current_chunk)
                current_chunk = line
            else:
                current_chunk = f"{current_chunk}\n{line}" if current_chunk else line
        if current_chunk: script_chunks.append(current_chunk)

        if len(script_chunks) > 1:
            logging.info(f"Script is long, splitting into {len(script_chunks)} chunks to ensure quality.")

        all_audio_data = []

        for i, chunk in enumerate(script_chunks):
            chunk = chunk.strip()
            if not chunk:
                logging.info(f"Skipping empty chunk {i+1}/{len(script_chunks)}")
                continue

            logging.info(f"Generating audio for chunk {i+1}/{len(script_chunks)}...")
            
            instruction = (
                "You are a highly realistic human voice actor. Deliver the following script with "
                "natural emotion, dynamic pacing, breathing, and conversational tone to completely "
                "eliminate any robotic feel. Do not read this instruction, ONLY read the script:\\n\\n"
            )
            
            payload = {
                "contents": [{"parts": [{"text": instruction + chunk}]}],
                "generationConfig": {"responseModalities": ["AUDIO"]},
                "safetySettings": [
                    {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
                    {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
                    {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
                    {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"}
                ]
            }
            
            if is_multi_speaker_script:
                 payload["generationConfig"]["speechConfig"] = {"multiSpeakerVoiceConfig": {"speakerVoiceConfigs": [
                    {"speaker": host_name, "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": tts_config["SPEAKER1"]}}},
                    {"speaker": guest_name, "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": tts_config["SPEAKER2"]}}}
                ]}}
            else:
                 payload["generationConfig"]["speechConfig"] = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": tts_config.get("SPEAKER1", "Kore")}}}

            
            response = requests.post(api_url, json=payload, timeout=300)
            response.raise_for_status()
            resp_json = response.json()
            candidates = resp_json.get("candidates", [])
            if not candidates: raise RuntimeError(f"TTS failed: No candidates in response. {resp_json}")
            
            parts = candidates[0].get("content", {}).get("parts", [])
            if not parts: raise RuntimeError(f"TTS failed: No content parts. Finish Reason: '{candidates[0].get('finishReason', 'UNKNOWN')}'.")

            audio_data = parts[0].get("inlineData", {}).get("data")
            if not audio_data: raise RuntimeError(f"TTS failed: No audio data. API may have returned text: '{parts[0].get('text', '')}'")
            
            all_audio_data.append(base64.b64decode(audio_data))

        logging.info("All audio chunks generated. Combining into a single file...")
        with wave.open(output_path, "wb") as wf:
            wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000)
            for audio_data in all_audio_data:
                wf.writeframes(audio_data)

    @handle_api_errors
    def generate_video_prompt(self, topic: str, script_segment: str, style_guide: str, content_style: str = "Podcast") -> str:
        logging.info(f"Generating dynamic video prompt for style '{content_style}' and segment...")
        profile = get_style_profile(content_style)
        video_style = profile["video"]
        # Allow user's custom style guide to augment the profile
        extra = f" Additional style notes: {style_guide}" if style_guide and style_guide.strip() else ""
        prompt = f"""
You are an expert prompt engineer for a text-to-video AI model.
Create ONE highly descriptive video prompt (under 100 words) for this specific scene.
Rules:
1. Visually describe the scene happening in the script segment.
2. The visual style MUST match: {video_style}{extra}
3. IMPORTANT: If characters are in the scene, explicitly describe dynamic human poses and cinematic motion (e.g., gesturing enthusiastically, walking toward the camera, leaning in closely). Avoid stiff, static standing poses.
4. Output ONLY the final video prompt, nothing else.
TOPIC: {topic}
SCENE DIALOGUE/NARRATION: '{script_segment}'
Generate the final video prompt now.
"""
        return self._generate_text(prompt).strip().replace('"', '')

    @handle_api_errors
    def generate_search_query(self, topic: str, script_segment: str) -> str:
        """Generates a literal 2-3 word cinematography search query (avoiding ambiguous stock words)."""
        prompt = f"""You are a film editor choosing stock B-roll for a video about "{topic}".
Spoken line: "{script_segment[:260]}"

Return ONLY a concrete 2-3 word visual search query describing a LITERAL physical scene/object to film.
STRICT RULES:
- NEVER use ambiguous/abstract words that stock sites misinterpret (NEVER write "agent", "cloud", "chip", "virus", "bug", "python", "java", "model", "network").
- Instead write literal visual scenes: e.g. "developer laptop dark", "microchip circuit macro", "modern server room", "futuristic neon city", "person typing code", "robotic hand metal".
- Output ONLY 2-3 lowercase words, no quotes, no punctuation."""
        raw = (self._generate_text(prompt) or "").strip().lower()
        clean = re.sub(r'[^a-z0-9\s]', '', raw).strip()
        words = clean.split()[:3]
        return " ".join(words) if words else "futuristic technology dark"


    @handle_api_errors
    def vertex_ai_text_to_video(self, prompt: str, output_path: str, aspect_ratio: str):
        if not vertexai: 
            raise RuntimeError("Vertex AI libraries not installed correctly.")
        
        logging.info(f"Generating video with Vertex AI: '{prompt}'")
        vertexai.init()
        model = GenerativeModel(VEO_MODEL_ID)
        final_prompt = f"{prompt} The video must be in a {aspect_ratio} aspect ratio."
        
        logging.info("Sending video generation request to Vertex AI...")
        response = model.generate_content(
            [final_prompt],
            generation_config={"response_mime_type": "video/mp4"}
        )

        video_part = response.candidates[0].content.parts[0]
        if "video" not in video_part.mime_type:
            raise RuntimeError(f"Vertex AI did not return a video. Response: {response.text}")
            
        video_bytes = video_part._raw_part.inline_data.data
        with open(output_path, "wb") as f:
            f.write(video_bytes)
        logging.info(f"Vertex AI video saved to {output_path}")


class WaveSpeedClient:
    """Client for securely interacting with the WaveSpeed AI routing endpoints."""
    def __init__(self, api_key):
        self.api_key = api_key

    def _download_output(self, url, output_path):
        if not isinstance(url, str) or not url.startswith(("https://", "http://")):
            raise RuntimeError("WaveSpeed returned an invalid output URL.")
        response = requests.get(url, timeout=120)
        response.raise_for_status()
        if not response.content:
            raise RuntimeError("WaveSpeed returned an empty output asset.")
        with open(output_path, "wb") as f:
            f.write(response.content)

    def _poll_and_download(self, req_id: str, output_path: str, timeout: int = 600):
        if not isinstance(req_id, str) or not req_id.strip():
            raise RuntimeError("WaveSpeed submission did not return a prediction ID.")
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        poll_url = WAVESPEED_POLL_URL.format(req_id)
        start_time = time.time()
        while time.time() - start_time < timeout:
            poll_response = requests.get(poll_url, headers=headers, timeout=60)
            poll_response.raise_for_status()
            status = poll_response.json().get("data", {}).get("status")
            if status == "completed":
                logging.info("Generation completed dynamically. Downloading output asset...")
                data = poll_response.json().get("data", {})
                outputs = data.get("outputs", [])
                if not outputs:
                    raise RuntimeError("WaveSpeed Model task completed but returned no outputs.")
                url = outputs[0] if isinstance(outputs, list) else outputs.get("url", str(outputs))
                self._download_output(url, output_path)
                logging.info(f"Asset successfully saved to {output_path}"); return
            elif status in ("failed", "cancelled", "timeout", "deleted"):
                raise RuntimeError(f"WaveSpeed Model task {status}: {poll_response.json()['data'].get('error')}")
            else:
                logging.info(f"Task status is '{status}'. Yielding and Waiting...")
                time.sleep(10)
        raise TimeoutError("WaveSpeed model request timed out tracking loop.")

    def text_to_video(self, model_id: str, prompt: str, output_path: str, size: str):
        if not self.api_key: raise ValueError("WaveSpeed AI key is missing.")
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        api_url = WAVESPEED_BASE_ENDPOINT.format(model_id)
        # Map human-readable size strings to the short aspect_ratio format WaveSpeed expects
        aspect_ratio_map = {
            "16:9 (Horizontal)": "16:9",
            "9:16 (Vertical)": "9:16",
            "1:1 (Square)": "1:1",
            "16:9": "16:9",
            "9:16": "9:16",
            "1:1": "1:1",
        }
        aspect_ratio = aspect_ratio_map.get(size, "16:9")
        payload = {"prompt": prompt, "aspect_ratio": aspect_ratio}
        logging.info(f"Sending video task to WaveSpeed via {model_id}...")
        initial_response = requests.post(api_url, headers=headers, json=payload, timeout=120)
        if not initial_response.ok:
            logging.error(f"WaveSpeed video error ({initial_response.status_code}): {initial_response.text}")
        initial_response.raise_for_status()
        req_id = initial_response.json().get("data", {}).get("id")
        self._poll_and_download(req_id, output_path, timeout=600)

    def text_to_image(self, model_id: str, prompt: str, output_path: str, size: str = "16:9"):
        if not self.api_key: raise ValueError("WaveSpeed AI key is missing.")
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        api_url = WAVESPEED_BASE_ENDPOINT.format(model_id)
        aspect = str(size).split()[0] if size else "16:9"
        payload = {"prompt": prompt, "output_format": "png", "aspect_ratio": aspect if aspect in ("16:9", "9:16", "1:1") else "16:9"}
        logging.info(f"Sending image task to WaveSpeed via {model_id}...")
        initial_response = requests.post(api_url, headers=headers, json=payload, timeout=120)
        initial_response.raise_for_status()
        req_id = initial_response.json().get("data", {}).get("id")
        self._poll_and_download(req_id, output_path, timeout=600)

    def generate_speech(self, text: str, voice: str, output_path: str, model_id: str = "elevenlabs/multilingual-v2"):
        return self.text_to_speech(model_id=model_id, text=text, output_path=output_path, voice=voice)

    def text_to_speech(self, model_id: str, text: str, output_path: str, voice: str = "Brian"):
        if not self.api_key: raise ValueError("WaveSpeed AI key is missing.")
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        api_url = WAVESPEED_BASE_ENDPOINT.format(model_id)
        payload = {"text": text, "voice_id": voice}
        logging.info(f"Sending text-to-speech task to WaveSpeed via {model_id}...")
        initial_response = requests.post(api_url, headers=headers, json=payload, timeout=120)
        initial_response.raise_for_status()
        
        resp_json = initial_response.json()
        if "url" in resp_json:
             url = resp_json["url"]
             self._download_output(url, output_path)
             return
             
        req_id = resp_json.get("data", {}).get("id")
        self._poll_and_download(req_id, output_path, timeout=600)

class PixabayClient:
    """Client for fetching deduplicated HD stock videos & stock photos from Pixabay."""
    def __init__(self, api_key):
        self.api_key = api_key
        
    def download_video(self, query: str, output_path: str, is_vertical: bool = False, exclude_urls=None):
        """Searches Pixabay for a unique video matching query and downloads it. Returns (ok, url)."""
        if not self.api_key:
            logging.warning("Pixabay API key not provided. Skipping stock video search.")
            return False, None
        exclude = exclude_urls if exclude_urls is not None else set()
        logging.info(f"Searching Pixabay video: '{query}'")
        try:
            orientation = "vertical" if is_vertical else "horizontal"
            url = f"https://pixabay.com/api/videos/?key={self.api_key}&q={requests.utils.quote(query)}&per_page=10&safesearch=true&orientation={orientation}"
            resp = requests.get(url, timeout=15)
            resp.raise_for_status()
            hits = resp.json().get("hits") or []
            if not hits:
                # Retry without strict orientation filter so we still get relevant footage
                url2 = f"https://pixabay.com/api/videos/?key={self.api_key}&q={requests.utils.quote(query)}&per_page=10&safesearch=true"
                resp2 = requests.get(url2, timeout=15)
                if resp2.ok:
                    hits = resp2.json().get("hits") or []
            if not hits:
                return False, None

            video_url = None
            for hit in hits:
                videos = hit.get("videos", {})
                cand = None
                for size in ["large", "medium", "small"]:
                    if size in videos and videos[size].get("url"):
                        cand = videos[size]["url"]
                        break
                if cand and cand not in exclude:
                    video_url = cand
                    break
            if not video_url:
                return False, None

            vid_resp = requests.get(video_url, timeout=30)
            vid_resp.raise_for_status()
            with open(output_path, "wb") as f:
                f.write(vid_resp.content)
            return True, video_url
        except Exception as e:
            logging.error(f"Failed to fetch Pixabay video for '{query}': {e}")
            return False, None

    def download_image(self, query: str, output_path: str, is_vertical: bool = False, exclude_urls=None):
        """Searches Pixabay for a unique HD stock photo matching query and downloads it. Returns (ok, url)."""
        if not self.api_key:
            return False, None
        exclude = exclude_urls if exclude_urls is not None else set()
        logging.info(f"Searching Pixabay HD photo: '{query}'")
        try:
            orientation = "vertical" if is_vertical else "horizontal"
            url = f"https://pixabay.com/api/?key={self.api_key}&q={requests.utils.quote(query)}&image_type=photo&per_page=12&safesearch=true&orientation={orientation}"
            resp = requests.get(url, timeout=15)
            resp.raise_for_status()
            hits = resp.json().get("hits") or []
            if not hits:
                url2 = f"https://pixabay.com/api/?key={self.api_key}&q={requests.utils.quote(query)}&image_type=photo&per_page=12&safesearch=true"
                resp2 = requests.get(url2, timeout=15)
                if resp2.ok:
                    hits = resp2.json().get("hits") or []
            if not hits:
                return False, None

            img_url = None
            for hit in hits:
                cand = hit.get("largeImageURL") or hit.get("webformatURL")
                if cand and cand not in exclude:
                    img_url = cand
                    break
            if not img_url:
                return False, None

            img_resp = requests.get(img_url, timeout=25)
            img_resp.raise_for_status()
            with open(output_path, "wb") as f:
                f.write(img_resp.content)
            return True, img_url
        except Exception as e:
            logging.error(f"Failed to fetch Pixabay photo for '{query}': {e}")
            return False, None
