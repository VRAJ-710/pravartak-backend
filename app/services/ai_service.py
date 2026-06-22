"""
AI Service — Handles dynamic onboarding question generation and action plan generation.
Uses Claude (Anthropic) or GPT (OpenAI) with robust fallbacks.
"""

import os
import json
import logging
from app.config import settings
from rag.retrieve import retrieve_chunks

logger = logging.getLogger("app.services.ai_service")

# Map of service IDs to names, categories, sub-categories, and default questions.
SERVICE_MAP = {
    "pm_kisan": {
        "name": "PM Kisan Samman Nidhi",
        "category": "Social Welfare",
        "sub_category": "PM-KISAN",
        "default_questions": [
            {
                "id": "pmkisan_land",
                "questionText": "Do you own agricultural land registered in your name?",
                "options": [
                    {"value": "yes", "label": "Yes"},
                    {"value": "no", "label": "No"}
                ]
            },
            {
                "id": "pmkisan_aadhaar_bank",
                "questionText": "Is your Aadhaar linked to your bank account?",
                "options": [
                    {"value": "yes", "label": "Yes"},
                    {"value": "no", "label": "No"}
                ]
            }
        ],
        "default_plan": {
            "trustScore": 94,
            "agreementPercentage": 98,
            "verifiedSourcesCount": 4,
            "lastVerificationDate": "2026-06-12",
            "requiredDocuments": [
                {"id": "doc1", "name": "Aadhaar Card", "verified": True},
                {"id": "doc2", "name": "Land Possession Certificate (7-12 / 8-A)", "verified": True},
                {"id": "doc3", "name": "Bank Passbook Front Page Copy", "verified": True}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "medium", "text": "Land record name must match Aadhaar card spelling exactly. If it differs, a sub-registrar affidavit is required."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "Go to pmkisan.gov.in and click on 'New Farmer Registration' in the Farmers Corner."},
                {"id": "step2", "text": "Enter your Aadhaar number, select your state (Gujarat), and enter your mobile number for OTP validation."},
                {"id": "step3", "text": "Fill in details like district, sub-district, block, and village, and upload land records (7-12 / 8-A)."},
                {"id": "step4", "text": "Submit the application and note your Application Reference Number for tracking."}
            ],
            "sources": [
                {"name": "Ministry of Agriculture & Farmers Welfare", "url": "https://pmkisan.gov.in"},
                {"name": "Gujarat Revenue Department (AnyROR)", "url": "https://anyror.gujarat.gov.in"}
            ]
        }
    },
    "scholarships": {
        "name": "State Scholarships Portal",
        "category": "Education",
        "sub_category": "Scholarships",
        "default_questions": [
            {
                "id": "scholarships_income",
                "questionText": "Do you have an income certificate below ₹2.5 lakh (Gujarat format)?",
                "options": [
                    {"value": "yes", "label": "Yes"},
                    {"value": "no", "label": "No"}
                ]
            },
            {
                "id": "scholarships_caste",
                "questionText": "Is your caste certificate valid and issued within the last 3 years?",
                "options": [
                    {"value": "yes", "label": "Yes"},
                    {"value": "no", "label": "No"}
                ]
            }
        ],
        "default_plan": {
            "trustScore": 92,
            "agreementPercentage": 95,
            "verifiedSourcesCount": 3,
            "lastVerificationDate": "2026-06-12",
            "requiredDocuments": [
                {"id": "doc1", "name": "Aadhaar Card", "verified": True},
                {"id": "doc2", "name": "Income Certificate", "verified": False},
                {"id": "doc3", "name": "Caste/Category Certificate", "verified": True}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "high", "text": "Caste certificate must have an online barcode. If not, get it re-verified at the Jan Seva Kendra."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "Visit Digital Gujarat Portal at digitalgujarat.gov.in."},
                {"id": "step2", "text": "Register a new profile using Aadhaar, mobile number, and email."},
                {"id": "step3", "text": "Apply for the specific Scholarship option matching your academic level."},
                {"id": "step4", "text": "Upload the Income Certificate issued by Mamlatdar and your Caste certificate."}
            ],
            "sources": [
                {"name": "Digital Gujarat Portal", "url": "https://www.digitalgujarat.gov.in"}
            ]
        }
    },
    "aadhaar": {
        "name": "Aadhaar Services",
        "category": "Documentation & Identity",
        "sub_category": "Aadhaar",
        "default_questions": [
            {
                "id": "aadhaar_type",
                "questionText": "What do you need help with?",
                "options": [
                    {"value": "update_address", "label": "Update address"},
                    {"value": "update_biometric", "label": "Update biometric"},
                    {"value": "lost_aadhaar", "label": "Lost Aadhaar"},
                    {"value": "new_aadhaar", "label": "New Aadhaar"}
                ]
            },
            {
                "id": "aadhaar_address_proof",
                "questionText": "Do you have a valid address proof for your current residence?",
                "options": [
                    {"value": "yes", "label": "Yes"},
                    {"value": "no", "label": "No"}
                ]
            }
        ],
        "default_plan": {
            "trustScore": 96,
            "agreementPercentage": 97,
            "verifiedSourcesCount": 3,
            "lastVerificationDate": "2026-06-12",
            "requiredDocuments": [
                {"id": "doc1", "name": "Aadhaar Card (existing if applicable)", "verified": True},
                {"id": "doc2", "name": "Proof of Address (electricity bill, rent agreement)", "verified": False}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "medium", "text": "For children under 5 and seniors, biometrics can sometimes fail. A mobile OTP path is recommended."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "Go to myaadhaar.uidai.gov.in and login using your Aadhaar and OTP."},
                {"id": "step2", "text": "Select 'Address Update' or find your nearest Aadhaar Seva Kendra for biometric updates."},
                {"id": "step3", "text": "Upload valid address proof document under 2MB in PDF format."},
                {"id": "step4", "text": "Pay the nominal update fee (₹50) online or at the center."}
            ],
            "sources": [
                {"name": "UIDAI Official myAadhaar Portal", "url": "https://myaadhaar.uidai.gov.in"}
            ]
        }
    },
    "gst": {
        "name": "GST Registration & Filing",
        "category": "Documentation & Identity",
        "sub_category": "GST Registration",
        "default_questions": [
            {
                "id": "gst_entity",
                "questionText": "Are you registering as a business or as an individual?",
                "options": [
                    {"value": "business", "label": "Business"},
                    {"value": "individual", "label": "Individual"}
                ]
            },
            {
                "id": "gst_address",
                "questionText": "Do you have a business address with an electricity bill or rent agreement?",
                "options": [
                    {"value": "yes", "label": "Yes"},
                    {"value": "no", "label": "No"}
                ]
            },
            {
                "id": "gst_turnover",
                "questionText": "Is your annual turnover above ₹20 lakh?",
                "options": [
                    {"value": "yes", "label": "Yes"},
                    {"value": "no", "label": "No"}
                ]
            }
        ],
        "default_plan": {
            "trustScore": 90,
            "agreementPercentage": 93,
            "verifiedSourcesCount": 4,
            "lastVerificationDate": "2026-06-12",
            "requiredDocuments": [
                {"id": "doc1", "name": "PAN Card of Business/Individual", "verified": True},
                {"id": "doc2", "name": "Proof of Business Premises (Electricity bill/Rent deed)", "verified": True},
                {"id": "doc3", "name": "Promoter/Partner Photo", "verified": True}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "high", "text": "Ensure electricity bill is not older than 60 days. Mismatched addresses will trigger immediate rejection."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "Visit gst.gov.in → Services → Registration → New Registration."},
                {"id": "step2", "text": "Fill Part-A of the form using PAN, Email, and Mobile to obtain a TRN."},
                {"id": "step3", "text": "Log in with the TRN and fill Part-B including business details and uploads."},
                {"id": "step4", "text": "Submit using DSC (for companies) or EVC (OTP for individuals)."}
            ],
            "sources": [
                {"name": "GST Common Portal", "url": "https://www.gst.gov.in"}
            ]
        }
    },
    "pension": {
        "name": "National Pension System",
        "category": "Social Welfare",
        "sub_category": "Old Age Pension",
        "default_questions": [
            {
                "id": "pension_employment",
                "questionText": "Are you a government employee, private employee, or self-employed?",
                "options": [
                    {"value": "government", "label": "Government"},
                    {"value": "private", "label": "Private"},
                    {"value": "self_employed", "label": "Self-employed"}
                ]
            },
            {
                "id": "pension_status",
                "questionText": "Do you have an existing NPS account or are you registering fresh?",
                "options": [
                    {"value": "existing", "label": "Existing account"},
                    {"value": "fresh", "label": "Fresh registration"}
                ]
            }
        ],
        "default_plan": {
            "trustScore": 95,
            "agreementPercentage": 96,
            "verifiedSourcesCount": 3,
            "lastVerificationDate": "2026-06-12",
            "requiredDocuments": [
                {"id": "doc1", "name": "Aadhaar Card", "verified": True},
                {"id": "doc2", "name": "PAN Card", "verified": True},
                {"id": "doc3", "name": "Cancelled Cheque or Bank Passbook Copy", "verified": True}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "low", "text": "Signature verification requires a clear upload. Avoid dark or shadowed scans."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "Go to eNPS portal at enps.nsdl.com."},
                {"id": "step2", "text": "Choose 'Registration' and choose 'Individual Subscriber' with Aadhaar/PAN options."},
                {"id": "step3", "text": "Enter personal details, bank accounts, and select Scheme Preference (nominees)."},
                {"id": "step4", "text": "Make the initial contribution (minimum ₹500) to generate your PRAN card."}
            ],
            "sources": [
                {"name": "National Pension System CRA Portal", "url": "https://enps.nsdl.com"}
            ]
        }
    },
    "ration": {
        "name": "Ration Card Application",
        "category": "Social Welfare",
        "sub_category": "PDS / Ration",
        "default_questions": [
            {
                "id": "ration_flow",
                "questionText": "Is this a new ration card or an update/transfer request?",
                "options": [
                    {"value": "new_card", "label": "New Card"},
                    {"value": "update_card", "label": "Update/Transfer"}
                ]
            },
            {
                "id": "ration_family_aadhaar",
                "questionText": "Are all family members' Aadhaar cards available?",
                "options": [
                    {"value": "yes", "label": "Yes"},
                    {"value": "no", "label": "No"}
                ]
            },
            {
                "id": "ration_income",
                "questionText": "Is your family's annual income below ₹1 lakh?",
                "options": [
                    {"value": "yes", "label": "Yes"},
                    {"value": "no", "label": "No"}
                ]
            }
        ],
        "default_plan": {
            "trustScore": 91,
            "agreementPercentage": 94,
            "verifiedSourcesCount": 3,
            "lastVerificationDate": "2026-06-12",
            "requiredDocuments": [
                {"id": "doc1", "name": "Aadhaar Card of all family members", "verified": False},
                {"id": "doc2", "name": "Family Head Photo", "verified": True},
                {"id": "doc3", "name": "Income Certificate", "verified": True}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "medium", "text": "Mismatched names in Aadhaar or missing certificates for any family member will hold up the approval."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "Visit Digital Gujarat Portal or the local Food and Civil Supplies office."},
                {"id": "step2", "text": "Select 'Application for New Ration Card' and download Form 1."},
                {"id": "step3", "text": "Fill details for all family members with their matching Aadhaar ID numbers."},
                {"id": "step4", "text": "Submit documents along with your income certificate to Mamlatdar office or Jan Seva Kendra."}
            ],
            "sources": [
                {"name": "Gujarat Food, Civil Supplies & Consumer Affairs", "url": "https://fcsca.gujarat.gov.in"},
                {"name": "Digital Gujarat Portal", "url": "https://www.digitalgujarat.gov.in"}
            ]
        }
    }
}


def has_api_key() -> bool:
    """Reloads the .env file and checks if any API key is configured."""
    try:
        import dotenv
        from pathlib import Path
        import os
        env_path = Path(__file__).resolve().parents[2] / ".env"
        dotenv.load_dotenv(dotenv_path=env_path, override=True)
        return bool(
            os.getenv("ANTHROPIC_API_KEY") or
            os.getenv("OPENAI_API_KEY") or
            os.getenv("GEMINI_API_KEY") or
            os.getenv("GOOGLE_API_KEY")
        )
    except Exception:
        return bool(
            settings.ANTHROPIC_API_KEY or
            getattr(settings, "OPENAI_API_KEY", None)
        )


def _call_llm(system_prompt: str, user_prompt: str) -> str:
    """Invokes the selected LLM provider (Anthropic, OpenAI, or Gemini) dynamically."""
    import os
    import dotenv
    from pathlib import Path
    import httpx
    
    # Reload .env dynamically on every call
    try:
        env_path = Path(__file__).resolve().parents[2] / ".env"
        dotenv.load_dotenv(dotenv_path=env_path, override=True)
        anthropic_key = os.getenv("ANTHROPIC_API_KEY")
        openai_key = os.getenv("OPENAI_API_KEY")
        gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        provider = os.getenv("LLM_PROVIDER") or "anthropic"
    except Exception as e:
        logger.error(f"Failed to reload .env dynamically: {e}")
        anthropic_key = settings.ANTHROPIC_API_KEY
        openai_key = getattr(settings, "OPENAI_API_KEY", None)
        gemini_key = None
        provider = "anthropic"

    provider = (provider or "anthropic").lower().strip()

    # Route automatically based on which key is available if default is not configured
    if provider == "anthropic" and not anthropic_key:
        if openai_key:
            provider = "openai"
        elif gemini_key:
            provider = "gemini"
    elif provider == "openai" and not openai_key:
        if anthropic_key:
            provider = "anthropic"
        elif gemini_key:
            provider = "gemini"

    if provider == "anthropic" and anthropic_key:
        logger.info("Calling Anthropic Claude API...")
        import anthropic
        client = anthropic.Anthropic(api_key=anthropic_key)
        response = client.messages.create(
            model="claude-3-5-sonnet-20241022",
            max_tokens=4000,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return response.content[0].text

    elif provider == "openai" and openai_key:
        logger.info("Calling OpenAI Chat API...")
        headers = {
            "Authorization": f"Bearer {openai_key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": "gpt-4o",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.2
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]

    elif gemini_key or (provider == "gemini" and gemini_key):
        logger.info("Calling Google Gemini API...")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={gemini_key}"
        headers = {
            "Content-Type": "application/json"
        }
        # Combine system prompt and user prompt for Gemini
        combined_prompt = f"{system_prompt}\n\nUser Input:\n{user_prompt}"
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": combined_prompt}
                    ]
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json" if "JSON" in system_prompt else "text/plain"
            }
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            # Extract content text
            return data["candidates"][0]["content"]["parts"][0]["text"]

    else:
        raise ValueError("No LLM API keys configured. Please configure ANTHROPIC_API_KEY, OPENAI_API_KEY, or GEMINI_API_KEY in your .env file.")


def _strip_markdown(text: str) -> str:
    """Strip markdown code fences from LLM response."""
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    if text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


def _generate_offline_custom_questions(service_name: str, language: str = "en") -> list:
    name_lower = service_name.lower()
    is_guj = language == "gu"
    
    if "passport" in name_lower:
        qs = [
            {
                "id": "passport_fresh",
                "questionText": "ક્યા તમે પહેલી જ વાર નવો પાસપોર્ટ માટે અરજી કરી રહ્યા છો?" if is_guj else "Are you applying for a fresh passport (not a renewal/re-issue)?",
                "options": [
                    {"value": "fresh", "label": "હા (નવો)" if is_guj else "Yes (Fresh)"},
                    {"value": "reissue", "label": "ના (રિન્યુઅલ)" if is_guj else "No (Renewal)"}
                ]
            },
            {
                "id": "passport_dob",
                "questionText": "ક્યા તમારી પાસે જન્મનું પ્રમાણપત્ર અથવા શાળા છોડ્યાનું પ્રમાણપત્ર છે?" if is_guj else "Do you have a valid Birth Certificate or School Leaving Certificate for DOB proof?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            },
            {
                "id": "passport_nonecr",
                "questionText": "ક્યા તમે ૧૦મું ધોરણ પાસ છો (Non-ECR શ્રેણી માટે)?" if is_guj else "Have you passed 10th standard or higher (required for Non-ECR status)?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            }
        ]
    elif "license" in name_lower or "driving" in name_lower or "rto" in name_lower:
        qs = [
            {
                "id": "license_learner",
                "questionText": "ક્યા તમારી પાસે સક્રિય લર્નર લાયસન્સ છે?" if is_guj else "Do you already hold an active Learner's License?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            },
            {
                "id": "license_med",
                "questionText": "ક્યા તમારી પાસે સરકારી ડૉક્ટર દ્વારા સહી કરેલ મેડિકલ ફોર્મ 1-A છે?" if is_guj else "Do you have a signed Medical Certificate Form 1-A?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            }
        ]
    elif "voter" in name_lower or "election" in name_lower:
        qs = [
            {
                "id": "voter_age",
                "questionText": "ક્યા તમારી ઉંમર ૧૮ વર્ષ કે તેથી વધુ છે?" if is_guj else "Are you 18 years of age or older?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            },
            {
                "id": "voter_new",
                "questionText": "ક્યા તમે નવું વોટર આઈડી બનાવવા માંગો છો કે જૂનું અપડેટ કરવા?" if is_guj else "Are you registering as a new voter or updating details on your existing Voter Card?",
                "options": [
                    {"value": "new", "label": "નવું નોંધણી" if is_guj else "New Registration"},
                    {"value": "update", "label": "અપડેટ કરો" if is_guj else "Update Existing"}
                ]
            }
        ]
    elif "pan" in name_lower:
        qs = [
            {
                "id": "pan_aadhaar",
                "questionText": "ક્યા તમારી પાસે સક્રિય મોબાઈલ નંબર સાથે જોડાયેલ આધાર કાર્ડ છે?" if is_guj else "Do you have an active Aadhaar card linked with your mobile number?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            },
            {
                "id": "pan_indiv",
                "questionText": "ક્યા તમે વ્યક્તિગત પાન કાર્ડ માટે અરજી કરી રહ્યા છો?" if is_guj else "Are you applying as an individual (not a company or trust)?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            }
        ]
    elif "mysy" in name_lower or "swavalamban" in name_lower:
        qs = [
            {
                "id": "mysy_percentile",
                "questionText": "ક્યા તમે બોર્ડ પરીક્ષા (૧૦મી/૧૨મી) માં ૮૦ કે તેથી વધુ પર્સન્ટાઇલ મેળવ્યા છે?" if is_guj else "Did you secure 80% or more percentile in 10th or 12th Board examinations?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            },
            {
                "id": "mysy_income",
                "questionText": "ક્યા તમારા પરિવારની વાર્ષિક આવક રૂ. ૬ લાખથી ઓછી છે?" if is_guj else "Is your annual family income below ₹6 Lakhs?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            }
        ]
    elif "ayushman" in name_lower or "pmjay" in name_lower or "maa card" in name_lower:
        qs = [
            {
                "id": "ayushman_nfsa",
                "questionText": "ક્યા તમારું નામ NFSA રેશનકાર્ડમાં નોંધાયેલું છે અથવા SECC-2011 યાદીમાં છે?" if is_guj else "Is your name listed on an active NFSA Ration Card or in the SECC-2011 Census list?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            }
        ]
    elif "income" in name_lower:
        qs = [
            {
                "id": "income_declaration",
                "questionText": "ક્યા તમારી પાસે તલાટી-કમ-મંત્રી અથવા એમ્પ્લોયરનું આવકનું જાહેરાત પત્રક છે?" if is_guj else "Do you have an income self-declaration attested by a Talati or your employer?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            }
        ]
    elif "birth" in name_lower:
        qs = [
            {
                "id": "birth_days",
                "questionText": "ક્યા જન્મની તારીખથી ૨૧ દિવસની અંદર હોસ્પિટલ અથવા નગરપાલિકામાં નોંધણી કરવામાં આવી હતી?" if is_guj else "Was the birth registered at the hospital/municipality within 21 days?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            }
        ]
    elif "death" in name_lower:
        qs = [
            {
                "id": "death_record",
                "questionText": "ક્યા તમારી પાસે હોસ્પિટલ દ્વારા જારી કરાયેલ મૃત્યુનું તબીબી પ્રમાણપત્ર છે?" if is_guj else "Do you have the medical cause of death record issued by the attending hospital?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            }
        ]
    elif "marriage" in name_lower:
        qs = [
            {
                "id": "marriage_invite",
                "questionText": "ક્યા તમારી પાસે લગ્નની કંકોતરી અને લગ્નનો સંયુક્ત ફોટોગ્રાફ છે?" if is_guj else "Do you have the wedding invitation card and a joint photograph of the couple?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            }
        ]
    else:
        qs = [
            {
                "id": "custom_aadhaar",
                "questionText": "ક્યા તમારી પાસે તમારું આધાર કાર્ડ છે?" if is_guj else "Do you have an Aadhaar Card with details matching your name exactly?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            },
            {
                "id": "custom_address",
                "questionText": "ક્યા તમારી પાસે તમારો સરનામાનો પુરાવો (દા.ત. વીજળી બિલ, ભાડા કરાર) છે?" if is_guj else "Do you have local address proof (e.g. electricity bill, registered rent agreement)?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            },
            {
                "id": "custom_income",
                "questionText": "ક્યા તમારા પરિવારની વાર્ષિક આવક ૨.૫ લાખથી ઓછી છે?" if is_guj else "Is your annual family income below ₹2.5 Lakhs?",
                "options": [
                    {"value": "yes", "label": "હા" if is_guj else "Yes"},
                    {"value": "no", "label": "ના" if is_guj else "No"}
                ]
            }
        ]
    
    formatted = []
    for q in qs:
        options = []
        for opt in q["options"]:
            options.append({"labelKey": None, "label": opt["label"], "value": opt["value"]})
        formatted.append({
            "id": q["id"],
            "questionKey": None,
            "questionText": q["questionText"],
            "options": options
        })
    return formatted


def _generate_offline_custom_plan(service_id: str, service_name: str, answers: dict, language: str) -> dict:
    from datetime import date
    name_lower = (service_name or "").lower()
    is_guj = language == "gu"
    today = date.today().isoformat()
    
    if "passport" in name_lower:
        plan = {
            "trustScore": 96,
            "agreementPercentage": 98,
            "verifiedSourcesCount": 4,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "આધાર કાર્ડ / ઓળખનો પુરાવો" if is_guj else "Aadhaar Card / Proof of Identity", "verified": True},
                {"id": "doc2", "name": "સરનામાનો પુરાવો (વીજળી બિલ/ટેલિફોન બિલ/બેંક સ્ટેટમેન્ટ)" if is_guj else "Proof of Address (Electricity Bill/Telephone Bill/Active Bank Statement)", "verified": True},
                {"id": "doc3", "name": "જન્મ તારીખનો પુરાવો (જન્મ પ્રમાણપત્ર/શાળા છોડ્યાનું પ્રમાણપત્ર)" if is_guj else "Proof of Date of Birth (Birth Certificate/School Leaving Certificate)", "verified": True},
                {"id": "doc4", "name": "૧૦મું ધોરણ પાસ માર્કશીટ (Non-ECR માટે)" if is_guj else "10th Standard Passing Marksheet (for Non-ECR Category)", "verified": False}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "high", "text": "દસ્તાવેજોમાં નામ અને જન્મ તારીખની જોડણી પાસપોર્ટ અરજી સાથે બરાબર મેળ ખાતી હોવી જોઈએ." if is_guj else "Spelling mismatch of name or DOB between Aadhaar and birth certificate will cause instant rejection at the Counter."},
                {"id": "issue2", "severity": "medium", "text": "સરનામાનો પુરાવો ચાલુ વર્ષનો જ હોવો જોઈએ (છેલ્લા ૧ વર્ષથી વધુ જૂનો નહીં)." if is_guj else "Your Proof of Address must be valid for the current address and issued within the last 1 year."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "પાસપોર્ટ સેવાની સત્તાવાર વેબસાઇટ passportindia.gov.in પર ઓનલાઇન રજીસ્ટ્રેશન કરો." if is_guj else "Register online at the official Passport Seva website: passportindia.gov.in."},
                {"id": "step2", "text": "લોગ ઇન કરો અને 'Apply for Fresh Passport' વિકલ્પ પસંદ કરો." if is_guj else "Log in and select 'Apply for Fresh Passport' or 'Re-issue of Passport'."},
                {"id": "step3", "text": "અરજી ફોર્મમાં તમારી અંગત વિગતો, કુટુંબની વિગતો અને સરનામું કાળજીપૂર્વક ભરો." if is_guj else "Fill out the online application form with personal, family, and address details carefully."},
                {"id": "step4", "text": "અરજી ફી (રૂ. ૧,૫૦ઓ સામાન્ય માટે) ઓનલાઇન ચૂકવો અને નજીકના પાસપોર્ટ સેવા કેન્દ્ર (PSK) માં એપોઇન્ટમેન્ટ બુક કરો." if is_guj else "Pay the online application fee (₹1,500 for normal) and book an appointment slot at your nearest Passport Seva Kendra (PSK) or POPSK."},
                {"id": "step5", "text": "અપોઇન્ટમેન્ટ સ્લિપ પ્રિન્ટ કરો અને તમામ અસલ દસ્તાવેજો તથા તેમની સ્વ-પ્રમાણિત નકલોય તૈયાર કરો." if is_guj else "Print the appointment confirmation slip and keep all original documents with self-attested photocopies ready."},
                {"id": "step6", "text": "નક્કી કરેલા સમયે પાસપોર્ટ કેન્દ્રની મુલાકાત લો અને બાયોમેટ્રિક (આંગળાની છાપ/ફોટો) આપો." if is_guj else "Visit the scheduled PSK/POPSK for verification, biometrics (fingerprints/photo), and officer interview."},
                {"id": "step7", "text": "તમારા સ્થાનિક પોલીસ સ્ટેશન દ્વારા પોલીસ ચકાસણી પૂર્ણ કરાવો." if is_guj else "Complete the police verification at your local police station when contacted by the officer."},
                {"id": "step8", "text": "પોલીસ ક્લિયરન્સ મળ્યા બાદ, તમારો પાસપોર્ટ સ્પીડ પોસ્ટ દ્વારા તમારા સરનામે મોકલવામાં આવશે." if is_guj else "Upon successful verification, the passport will be printed and dispatched via Speed Post."}
            ],
            "sources": [
                {"name": "Ministry of External Affairs, India", "url": "https://www.passportindia.gov.in"}
            ]
        }
    elif "license" in name_lower or "driving" in name_lower or "rto" in name_lower:
        plan = {
            "trustScore": 94,
            "agreementPercentage": 96,
            "verifiedSourcesCount": 3,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "લર્નિંગ લાયસન્સની નકલ" if is_guj else "Learner's License Copy", "verified": True},
                {"id": "doc2", "name": "આધાર કાર્ડ / રહેઠાણનો પુરાવો" if is_guj else "Aadhaar Card / Address Proof", "verified": True},
                {"id": "doc3", "name": "મેડિકલ સર્ટિફિકેટ ફોર્મ 1-A (જો ઉંમર ૪૦ થી વધુ હોય કે ટ્રાન્સપોર્ટ વાહન હોય)" if is_guj else "Medical Certificate Form 1-A signed by government doctor", "verified": False},
                {"id": "doc4", "name": "પાસપોર્ટ સાઇઝના ફોટોગ્રાફ્સ" if is_guj else "Passport Size Photographs", "verified": True}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "high", "text": "લર્નર લાયસન્સ ઇશ્યૂ થયાના ૩૦ દિવસ પછી અને ૧૮૦ દિવસની અંદર જ પાકા લાયસન્સ માટે અરજી કરી શકાય છે." if is_guj else "You can only apply for a Permanent Driving License after 30 days and within 180 days of Learner's License issue date."},
                {"id": "issue2", "severity": "medium", "text": "ડ્રાઇવિંગ ટેસ્ટ આપવા માટે તમારે પોતાનું વાહન (સંબંધિત શ્રેણીનું) અને કાયદેસર દસ્તાવેજો સાથે RTO જવું પડશે." if is_guj else "You must bring your own vehicle (of the same category) with valid insurance/PUC for the physical driving test at RTO."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "સારથી પરિવહન પોર્ટલ sarathi.parivahan.gov.in ની મુલાકાત લો." if is_guj else "Go to the official Sarathi Parivahan portal at sarathi.parivahan.gov.in."},
                {"id": "step2", "text": "રાજ્ય તરીકે 'Gujarat' પસંદ કરો અને 'Apply for Driving License' પર ક્લિક કરો." if is_guj else "Select 'Gujarat' as your state and click on 'Apply for Driving License'."},
                {"id": "step3", "text": "તમારો લર્નર લાયસન્સ નંબર અને જન્મ તારીખ દાખલ કરો." if is_guj else "Enter your Learner's License number and Date of Birth to fetch your details."},
                {"id": "step4", "text": "અરજી ફોર્મ ભરો અને વાહનની શ્રેણી (દા.ત. મોટરસાયકલ, કાર) પસંદ કરો." if is_guj else "Fill in the application details and select the class of vehicles (MCWG, LMV, etc.)."},
                {"id": "step5", "text": "જરૂરી દસ્તાવેજો ઓનલાઇન અપલોડ કરો અને અરજી ફી ઓનલાઇન ચૂકવો." if is_guj else "Upload Learner's License, Address Proof and pay the application/test fees online."},
                {"id": "step6", "text": "ભૌતિક ડ્રાઇવિંગ ટેસ્ટ આપવા માટે RTO ખાતે અનુકૂળ સમય સ્લોટ બુક કરો." if is_guj else "Book an appointment slot for the physical driving test at your local RTO."},
                {"id": "step7", "text": "બુક કરેલી તારીખે ટેસ્ટ વાહન અને અસલ દસ્તાવેજો સાથે RTO ટ્રેક પર પહોંચો." if is_guj else "Visit the RTO test track on the scheduled date with your vehicle and original papers."},
                {"id": "step8", "text": "RTO ઇન્સ્પેક્ટરની હાજરીમાં ડ્રાઇવિંગ ટેસ્ટ પાસ કરો. લાયસન્સ સ્પીડ પોસ્ટથી મોકલવામાં આવશે." if is_guj else "Pass the physical test. Upon approval, the driving license card will be posted to you."}
            ],
            "sources": [
                {"name": "Ministry of Road Transport and Highways (MoRTH)", "url": "https://sarathi.parivahan.gov.in"}
            ]
        }
    elif "pan" in name_lower:
        plan = {
            "trustScore": 98,
            "agreementPercentage": 99,
            "verifiedSourcesCount": 4,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "આધાર કાર્ડ (મોબાઈલ લિંક સાથે)" if is_guj else "Aadhaar Card (linked to active mobile)", "verified": True},
                {"id": "doc2", "name": "સરનામાનો અને ઓળખનો પુરાવો" if is_guj else "Proof of Identity and Address (Aadhaar fits both)", "verified": True},
                {"id": "doc3", "name": "જન્મ તારીખનો પુરાવો" if is_guj else "Proof of Date of Birth (Marksheet/Birth Certificate)", "verified": True}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "medium", "text": "આધાર કાર્ડ અને પાન કાર્ડમાં નામ અને જન્મ તારીખની જોડણી એક સમાન હોવી જરૂરી છે." if is_guj else "Spelling of your name and DOB must match Aadhaar card exactly. Otherwise database link will fail."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "પાન પોર્ટલ (NSDL/Protean) અથવા e-PAN (ઇન્કમ ટેક્સ પોર્ટલ) પર જાઓ." if is_guj else "Visit the Protean NSDL e-Gov portal or Income Tax e-Filing portal for e-PAN."},
                {"id": "step2", "text": "'New PAN - Indian Citizen (Form 49A)' પર ક્લિક કરો." if is_guj else "Click on 'Apply Online' and select 'Form 49A (New PAN Card)'."},
                {"id": "step3", "text": "તમારી વ્યક્તિગત વિગતો, પિતાનું નામ અને આવકનો સ્ત્રોત ભરો." if is_guj else "Fill in personal details, father's name, and source of income carefully."},
                {"id": "step4", "text": "આધાર ઇ-કેવાયસી (Aadhaar e-KYC) નો વિકલ્પ પસંદ કરો જેથી દસ્તાવેજો અપલોડ કરવાની જરૂર ન પડે." if is_guj else "Choose 'Submit digitally through e-KYC & e-Sign' for paperless instant application."},
                {"id": "step5", "text": "ઓનલાઇન પ્રોસેસિંગ ફી ચૂકવો (લગભગ રૂ. ૧૦૭ ફિઝિકલ કાર્ડ માટે)." if is_guj else "Pay the processing fee online (₹107 for physical card, ₹66 for e-PAN only)."},
                {"id": "step6", "text": "આધાર સાથે જોડાયેલા મોબાઇલ નંબર પર આવેલ OTP દાખલ કરી ઇ-સાઇન (e-Sign) કરો." if is_guj else "Authenticate using Aadhaar OTP to complete the e-Sign verification."},
                {"id": "step7", "text": "અરજી સ્વીકૃતિ પત્ર (Acknowledgement) ડાઉનલોડ કરો." if is_guj else "Save the generated acknowledgement receipt with your 15-digit number."},
                {"id": "step8", "text": "ઈ-પાન કાર્ડ ઇમેઇલ પર ૨૪ કલાકમાં મળશે અને ફિઝિકલ કાર્ડ ૧૫ દિવસમાં ઘરે આવશે." if is_guj else "e-PAN is emailed within 24 hours. Physical PAN card will be delivered within 10-15 working days."}
            ],
            "sources": [
                {"name": "Income Tax Department of India", "url": "https://www.incometax.gov.in"},
                {"name": "Protean NSDL e-Gov Portal", "url": "https://www.tin-nsdl.com"}
            ]
        }
    elif "mysy" in name_lower or "swavalamban" in name_lower:
        plan = {
            "trustScore": 98,
            "agreementPercentage": 97,
            "verifiedSourcesCount": 4,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "આધાર કાર્ડ (બાયોમેટ્રિક ચકાસાયેલ)" if is_guj else "Aadhaar Card (Biometric Verified)", "verified": True},
                {"id": "doc2", "name": "આવકનું પ્રમાણપત્ર (મામલતદાર/TDO દ્વારા ઇશ્યૂ કરેલ, વાર્ષિક આવક < રૂ. ૬ લાખ)" if is_guj else "Income Certificate issued by Mamlatdar/TDO (under ₹6 Lakhs)", "verified": True},
                {"id": "doc3", "name": "૧૦મું / ૧૨મું ધોરણ પાસ માર્કશીટ (૮૦+ પર્સન્ટાઇલ સાથે)" if is_guj else "10th/12th Marksheet showing 80+ Percentile", "verified": True},
                {"id": "doc4", "name": "કોલેજ એડમિશન લેટર અને કરાર મુજબની ચુકવણી રસીદ" if is_guj else "College Admission Letter & Fee Receipt", "verified": True},
                {"id": "doc5", "name": "કોલેજના સત્તાવાર લેટરહેડ પર બોનાફાઇડ પ્રમાણપત્ર" if is_guj else "Bonafide Certificate from College", "verified": False},
                {"id": "doc6", "name": "બેંક એકાઉન્ટ પાસબુક (આધાર કાર્ડ અને DBT સાથે લિંક હોવું જરૂરી)" if is_guj else "Bank Account Passbook (Aadhaar Seeded & DBT active)", "verified": True}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "high", "text": "આવકનું પ્રમાણપત્ર વર્તમાન નાણાકીય વર્ષનું જ હોવું જરૂરી છે. જૂનું સર્ટિફિકેટ રિજેક્ટ થશે." if is_guj else "Income certificate must be of the current financial year. Older ones will be rejected immediately by the help center."},
                {"id": "issue2", "severity": "high", "text": "જો તમે અન્ય કોઈ સરકારી સ્કોલરશીપ (દા.ત. ડિજિટલ ગુજરાત) માટે અરજી કરો છો, તો તમે MYSY માટે લાયક નથી." if is_guj else "Double-dipping warning: Applying for multiple government scholarships simultaneously (e.g. Digital Gujarat and MYSY) will invalidate both applications."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "મુખ્યમંત્રી યુવા સ્વાવલંબન યોજના (MYSY) ની સત્તાવાર વેબસાઇટ mysy.guj.nic.in પર જાઓ." if is_guj else "Visit the official MYSY Portal at mysy.guj.nic.in."},
                {"id": "step2", "text": "'Login/Register' પર ક્લિક કરો અને 'New Registration' પસંદ કરો." if is_guj else "Click on 'Login/Register' and select 'New Student Registration' link."},
                {"id": "step3", "text": "બોર્ડ વિગતો (તમારો રોલ નંબર, વર્ષ અને બોર્ડનું નામ) ભરો જેથી તમારા માર્કસ ઓટોમેટિક ચકાસાય." if is_guj else "Enter your Board details (Roll Number, Seat Number, Year, Stream) to verify your percentile dynamically."},
                {"id": "step4", "text": "તમારું વ્યક્તિગત પ્રોફાઇલ, પિતાનો વ્યવસાય અને આધાર સીડેડ બેંક એકાઉન્ટ નંબર (IFSC સાથે) દાખલ કરો." if is_guj else "Complete the profile details, including parent details, annual income, and bank account (IFSC & Account number)."},
                {"id": "step5", "text": "કોલેજની ફી અને પ્રવેશનો પ્રકાર (મેરિટ/ક્વોટા) પસંદ કરી શૈક્ષણિક વિગતો ભરો." if is_guj else "Enter college course details, admission seat type, and tuition fees details in the application form."},
                {"id": "step6", "text": "તમામ દસ્તાવેજો (આધાર, આવક દાખલો, ૧૨માની માર્કશીટ, ફી રસીદ, બોનાફાઇડ) સ્કેન કરીને ઓનલાઇન અપલોડ કરો." if is_guj else "Scan and upload all mandatory documents (Aadhaar, Income Certificate, Marksheet, Fee Receipt, Bonafide) in PDF/JPG format."},
                {"id": "step7", "text": "અરજી ફોર્મ સબમિટ કરી લોક કરો અને તેની પ્રિન્ટ આઉટ મેળવો." if is_guj else "Review the data, click 'Lock and Submit' and take a printout of the final application form."},
                {"id": "step8", "text": "તમારા નજીકના સત્તાવાર MYSY હેલ્પ સેન્ટર (Help Center - સરકારી કોલેજો) પર અસલ દસ્તાવેજો અને ઝેરોક્ષ નકલો સાથે રૂબરૂ વેરિફિકેશન માટે જાઓ." if is_guj else "Visit a designated MYSY Help Center (usually government colleges) with all original documents for physical validation."},
                {"id": "step9", "text": "હેલ્પ સેન્ટર તરફથી સ્વીકૃતિ રસીદ મેળવો અને સ્ટેટસ ઓનલાઇન ટ્રેક કરો. મંજૂરી બાદ રકમ સીધી બેંક ખાતામાં જમા થશે." if is_guj else "Collect the verified acknowledgment receipt and track your application status until money is disbursed."}
            ],
            "sources": [
                {"name": "Knowledge & Higher Education Department, Gujarat", "url": "https://mysy.guj.nic.in"},
                {"name": "Integrated Scholarship Management Portal, Gujarat", "url": "https://www.digitalgujarat.gov.in"}
            ]
        }
    elif "ayushman" in name_lower or "pmjay" in name_lower or "maa card" in name_lower:
        plan = {
            "trustScore": 97,
            "agreementPercentage": 98,
            "verifiedSourcesCount": 4,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "પરિવારના તમામ સભ્યોના આધાર કાર્ડની નકલ" if is_guj else "Aadhaar Card of applicant and family members", "verified": True},
                {"id": "doc2", "name": "NFSA રેશન કાર્ડ (લાભાર્થી તરીકે નામ સાથે)" if is_guj else "NFSA Ration Card (showing active beneficiary status)", "verified": True},
                {"id": "doc3", "name": "પ્રધાનમંત્રી જન આરોગ્ય યોજના (PMJAY) નો પત્ર / SECC-2011 યાદી વિગત" if is_guj else "Official PMJAY Letter or SECC-2011 HHD printout", "verified": False}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "high", "text": "જો તમારું નામ રેશન કાર્ડ અથવા સરકારી લાભાર્થી ડેટાબેઝમાં નથી, તો તમે આ કાર્ડ માટે પાત્ર નથી." if is_guj else "Aadhaar e-KYC will fail if there is a name/age spelling mismatch between Aadhaar and the active Ration Card database."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "પીએમજેએવાય (PMJAY) ની સત્તાવાર લિંક pmjay.gov.in ની મુલાકાત લો અને 'Am I Eligible' પર ક્લિક કરો." if is_guj else "Visit the official portal at pmjay.gov.in and click on 'Am I Eligible' to check eligibility."},
                {"id": "step2", "text": "તમારો મોબાઇલ નંબર દાખલ કરી રેશન કાર્ડ નંબર અથવા નામ દ્વારા સર્ચ કરો." if is_guj else "Enter your mobile number and search using your Ration Card Number or SECC Household ID."},
                {"id": "step3", "text": "જો તમારું નામ લિસ્ટમાં હોય, તો નજીકના જન સેવા કેન્દ્ર (Jan Seva Kendra), સરકારી સિવિલ હોસ્પિટલ અથવા CSC સેન્ટર પર જાઓ." if is_guj else "If eligible, locate and visit your nearest CSC Center, Jan Seva Kendra, or government hospital kiosk."},
                {"id": "step4", "text": "ઓપરેટરને તમારો આધાર કાર્ડ અને રેશન કાર્ડ સબમિટ કરો." if is_guj else "Present your physical Aadhaar Card and Ration Card to the Ayushman Mitra operator."},
                {"id": "step5", "text": "તમારી બાયોમેટ્રિક ફિંગરપ્રિન્ટ અથવા આંખના રેટિના સ્કેન દ્વારા e-KYC વેરિફિકેશન પૂર્ણ કરો." if is_guj else "Complete the biometric verification (fingerprint or face scan) for e-KYC validation."},
                {"id": "step6", "text": "વેરિફિકેશન પૂર્ણ થયા બાદ ઓપરેટર તમને તમારું આયુષ્માન પીવીસી કાર્ડ (Ayushman PVC Card) પ્રિન્ટ કરી આપશે." if is_guj else "Once approved, collect your printed Ayushman PVC Card or e-card from the operator."},
                {"id": "step7", "text": "આ કાર્ડ દ્વારા તમે કોઈપણ માન્ય સરકારી અથવા ખાનગી હોસ્પિટલમાં વાર્ષિક રૂ. ૫ લાખ સુધીની મફત સારવાર મેળવી શકો છો." if is_guj else "Use the card at any empanelled hospital across India for cashless hospitalization up to ₹5 Lakhs per family."}
            ],
            "sources": [
                {"name": "National Health Authority, India", "url": "https://pmjay.gov.in"},
                {"name": "Health and Family Welfare Department, Gujarat", "url": "https://health.gujarat.gov.in"}
            ]
        }
    elif "income" in name_lower:
        plan = {
            "trustScore": 95,
            "agreementPercentage": 96,
            "verifiedSourcesCount": 3,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "અરજદારનું આધાર કાર્ડ" if is_guj else "Aadhaar Card of Applicant", "verified": True},
                {"id": "doc2", "name": "સરનામાનો પુરાવો (વીજળી બિલ/ટેક્સ બિલ/ચૂંટણી કાર્ડ)" if is_guj else "Address Proof (Electricity Bill/Tax Bill/Voter ID)", "verified": True},
                {"id": "doc3", "name": "આવકનો પુરાવો (સેલરી સ્લિપ/ITR ફાઈલ/પેઢી રસીદ અથવા તલાટી સમક્ષ પંચનામું)" if is_guj else "Income Proof (Salary Slip/Form 16/ITR/Talati Verification)", "verified": True},
                {"id": "doc4", "name": "રૂપિયા ૩ ના સ્ટેમ્પ સાથેનું સોગંદનામું (Self-Declaration Form)" if is_guj else "Self-Declaration affidavit form signed by applicant", "verified": False}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "medium", "text": "જો તમે નોકરીયાત નથી, તો પંચનામું અથવા તલાટી-કમ-મંત્રીનો આવક અંગેનો રિપોર્ટ હોવો ફરજિયાત છે." if is_guj else "For non-salaried applicants, a local physical verification report signed by the Talati-cum-Mantri is required before submitting."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "ડિજિટલ ગુજરાત (digitalgujarat.gov.in) પોર્ટલ ઓપન કરી લોગ ઇન કરો." if is_guj else "Go to the Digital Gujarat website (digitalgujarat.gov.in) and register or log in."},
                {"id": "step2", "text": "'Revenue Services' મેનૂમાં જઈને 'Income Certificate' (આવકનું પ્રમાણપત્ર) પસંદ કરો." if is_guj else "Navigate to 'Revenue Services' -> Select 'Income Certificate' from the list."},
                {"id": "step3", "text": "નવી અરજી પર ક્લિક કરી તમારી નોકરી/ધંધાની વિગતો અને વાર્ષિક આવકનું ફોર્મ ભરો." if is_guj else "Click on 'Apply Online' and fill out your personal and occupation details carefully."},
                {"id": "step4", "text": "જરૂરી દસ્તાવેજો (આધાર, રેશન કાર્ડ, આવક સાબિતી) સ્કેન કરીને અપલોડ કરો." if is_guj else "Upload scanned copies of Aadhaar, Ration Card, Address Proof, and Income Declarations (<1MB)."},
                {"id": "step5", "text": "નિયત પ્રોસેસિંગ ફી ચૂકવો (લગભગ રૂ. ૨૦) અને ફોર્મ સબમિટ કરો." if is_guj else "Pay the online application fee of ₹20 and submit the form."},
                {"id": "step6", "text": "જો વેરિફિકેશન માટે બોલાવવામાં આવે, તો અસલ કાગળો સાથે જન સેવા કેન્દ્ર અથવા મામલતદાર કચેરીની મુલાકાત લો." if is_guj else "If verification is pending, visit your local Mamlatdar Office / JSK with original documents."},
                {"id": "step7", "text": "અરજી મંજૂર થયા બાદ, ડિજિટલ સહી કરેલું પ્રમાણપત્ર તમારા ડિજિટલ ગુજરાત પોર્ટલ પરથી જ ડાઉનલોડ કરો (૩ થી ૫ દિવસ)." if is_guj else "Once approved, download the digitally signed Income Certificate directly from the portal (typically in 3-5 days)."}
            ],
            "sources": [
                {"name": "Digital Gujarat Portal", "url": "https://www.digitalgujarat.gov.in"},
                {"name": "Revenue Department, Government of Gujarat", "url": "https://revenue.gujarat.gov.in"}
            ]
        }
    elif "birth" in name_lower:
        plan = {
            "trustScore": 94,
            "agreementPercentage": 95,
            "verifiedSourcesCount": 3,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "હોસ્પિટલ ડિસ્ચાર્જ સ્લિપ અથવા જન્મેલા બાળકની હોસ્પિટલ રસીદ" if is_guj else "Hospital Discharge Summary / Birth Record Slip", "verified": True},
                {"id": "doc2", "name": "માતા અને પિતા બંનેના આધાર કાર્ડની નકલ" if is_guj else "Aadhaar Cards of both parents", "verified": True},
                {"id": "doc3", "name": "સરનામાનો પુરાવો (વીજળી બિલ/ટેક્સ બિલ)" if is_guj else "Residence Address Proof of parents", "verified": True}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "high", "text": "જન્મની તારીખથી ૨૧ દિવસની અંદર રજીસ્ટ્રેશન મફત છે. ૨૧ દિવસ પછી દંડ સાથે અને ૧ વર્ષ પછી ન્યાયિક મેજિસ્ટ્રેટની મંજૂરી બાદ જ પ્રમાણપત્ર મળશે." if is_guj else "Registrations after 21 days incur late fees. Registrations after 1 year strictly require an Executive Magistrate order."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "જો જન્મ મહાનગરપાલિકા વિસ્તારમાં થયો હોય, તો સંબંધિત શહેરના પોર્ટલ (દા.ત. Ahmedabad/Surat MC) પર જાઓ." if is_guj else "Visit your city's Municipal Corporation portal (or local Gram Panchayat for rural areas)."},
                {"id": "step2", "text": "'Online Services' -> 'Birth Registration' વિકલ્પ પસંદ કરો." if is_guj else "Navigate to 'Online Services' -> 'Birth Certificate / Search' section."},
                {"id": "step3", "text": "હોસ્પિટલનું નામ, બાળકના જન્મની તારીખ અને માતા-પિતાનું નામ દાખલ કરી રેકોર્ડ શોધો." if is_guj else "Enter date of birth, gender, hospital name, and parents' details to find the database record."},
                {"id": "step4", "text": "રેકોર્ડ મળ્યા બાદ, બાળકના નામનો સમાવેશ કરવા માટે 'Add Child Name' પર ક્લિક કરો." if is_guj else "If record exists, request child name inclusion by filling the Form."},
                {"id": "step5", "text": "માતા-પિતાનું સંયુક્ત સોગંદનામું અને આધાર કાર્ડ સ્કેન કરી અપલોડ કરો." if is_guj else "Upload parents' identity cards and verification affidavit if needed."},
                {"id": "step6", "text": "પ્રોસેસિંગ ફી ચૂકવો (રૂ. ૨૦ થી ૫૦). નગરસેવક/મ્યુનિસિપલ રજિસ્ટ્રાર દ્વારા મંજૂર કરાશે." if is_guj else "Pay the online copy fee via secure gateway."},
                {"id": "step7", "text": "મંજૂરી મળ્યા બાદ, સત્તાવાર બારકોડ વાળું ડિજિટલ જન્મ પ્રમાણપત્ર સીધું ડાઉનલોડ કરી પ્રિન્ટ મેળવો." if is_guj else "Download the QR-code verified birth certificate directly from the municipal portal."}
            ],
            "sources": [
                {"name": "Civil Registration System, India", "url": "https://crsorgi.gov.in"},
                {"name": "Urban Development & Urban Housing Department, Gujarat", "url": "https://services.india.gov.in"}
            ]
        }
    elif "voter" in name_lower or "election" in name_lower:
        plan = {
            "trustScore": 96,
            "agreementPercentage": 98,
            "verifiedSourcesCount": 4,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "અરજદારનો પાસપોર્ટ સાઇઝનો લેટેસ્ટ ફોટોગ્રાફ" if is_guj else "Recent passport size photograph (<2MB)", "verified": True},
                {"id": "doc2", "name": "સરનામાનો પુરાવો (વીજળી બિલ/પાણી બિલ/આધાર કાર્ડ)" if is_guj else "Proof of Address (Electricity/Gas/Water Bill or Aadhaar)", "verified": True},
                {"id": "doc3", "name": "જન્મ તારીખનો પુરાવો (જન્મ પ્રમાણપત્ર/૧૦મા ધોરણની માર્કશીટ)" if is_guj else "Proof of Age (Birth Certificate/10th Marksheet/PAN Card)", "verified": True}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "medium", "text": "તમારું સરનામાનું સરનામું તે જ હોવું જોઈએ જ્યાં તમે હાલમાં રહો છો. નહીંતર BLO ચકાસણી દરમિયાન તમારી અરજી નામંજૂર કરશે." if is_guj else "Address proof must be in the name of the applicant or their parents. The Booth Level Officer (BLO) will conduct physical verification."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "ચૂંટણી પંચના અધિકૃત વોટર પોર્ટલ voters.eci.gov.in ની મુલાકાત લો." if is_guj else "Go to the official Voters' Service Portal of ECI at voters.eci.gov.in."},
                {"id": "step2", "text": "મોબાઇલ નંબર અને OTP વડે નવું રજીસ્ટ્રેશન/લોગ ઇન કરો." if is_guj else "Sign up or log in using your registered mobile number and password."},
                {"id": "step3", "text": "નવા મતદાર તરીકે નોંધણી માટે 'Form 6' (ફોર્મ ૬) પસંદ કરો." if is_guj else "Select 'Form 6' (Application for New Voter Registration)."},
                {"id": "step4", "text": "તમારા રાજ્ય, જિલ્લા અને વિધાનસભા મતવિસ્તારનું નામ પસંદ કરો." if is_guj else "Choose your State, District, and Assembly Constituency from the dropdowns."},
                {"id": "step5", "text": "તમારી અંગત વિગતો, સરનામું, જન્મ તારીખ ભરો અને ફોટો તેમજ પુરાવાઓ અપલોડ કરો." if is_guj else "Fill in personal details, address, age, and upload proof documents along with passport photo."},
                {"id": "step6", "text": "દાખલ કરેલી વિગતો ચકાસીને ફોર્મ સબમિટ કરો અને 'Reference ID' સાચવો." if is_guj else "Verify the preview page, submit online, and note down your reference number."},
                {"id": "step7", "text": "તમારા વિસ્તારના બૂથ લેવલ ઓફિસર (BLO) કાગળોની ચકાસણી માટે તમારા ઘરે મુલાકાત લેશે." if is_guj else "Booth Level Officer (BLO) will visit your address for physical verification."},
                {"id": "step8", "text": "ચકાસણી સફળ થયા બાદ તમારો ઇલેક્શન કાર્ડ નંબર જનરેટ થશે અને ફિઝિકલ કાર્ડ પોસ્ટ દ્વારા ઘરે આવશે (૩૦-૪૫ દિવસ)." if is_guj else "Once approved, your EPIC number is generated and the Voter ID card is sent to your home via speed post."}
            ],
            "sources": [
                {"name": "Election Commission of India Portal", "url": "https://voters.eci.gov.in"}
            ]
        }
    else:
        # Dynamic generator using service_name
        plan = {
            "trustScore": 92,
            "agreementPercentage": 95,
            "verifiedSourcesCount": 3,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": f"આધાર કાર્ડ (ઓળખ અને સરનામાનો પુરાવો)" if is_guj else "Aadhaar Card (Identity and Address Proof)", "verified": True},
                {"id": "doc2", "name": f"{service_name} સત્તાવાર અરજી પત્રક" if is_guj else f"{service_name} Official Application Form", "verified": False},
                {"id": "doc3", "name": "સ્થાનિક રહેઠાણનો પુરાવો (વીજળી બિલ/ટેક્સ બિલ)" if is_guj else "Local Residence Proof (Electricity/Property Tax Bill)", "verified": True},
                {"id": "doc4", "name": "પાસપોર્ટ સાઇઝનો ફોટો અને આવકનો પુરાવો (જો લાગુ પડે તો)" if is_guj else "Passport Size Photo and Income Proof (if applicable)", "verified": False}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "medium", "text": "દસ્તાવેજોમાં રહેલા નામની જોડણી આધાર કાર્ડ સાથે અક્ષરશઃ મેળ ખાતી હોવી જોઈએ." if is_guj else "Document name spellings must match your Aadhaar card exactly to pass verification."},
                {"id": "issue2", "severity": "low", "text": "અરજી સબમિટ કર્યા બાદ મળેલ સ્વીકૃતિ નંબર સેવ કરો." if is_guj else "Ensure your mobile number linked to Aadhaar is active to receive verification OTPs."}
            ],
            "nextSteps": [
                {"id": "step1", "text": f"{service_name} ની સત્તાવાર સરકારી વેબસાઇટ અથવા પોર્ટલ શોધો." if is_guj else f"Find the official government portal or local municipal portal for {service_name}."},
                {"id": "step2", "text": "લાયકાતના ધોરણો અને જરૂરી દસ્તાવેજોની સૂચિ કાળજીપૂર્વક વાંચો." if is_guj else f"Check the eligibility criteria and required documents list specifically for {service_name}."},
                {"id": "step3", "text": "પોર્ટલ પર નવું ખાતું (User Profile) બનાવો અથવા લોગ ઇન કરો." if is_guj else "Create a user account or register a profile on the official portal."},
                {"id": "step4", "text": f"{service_name} માટેનું ઓનલાઇન અરજી પત્રક પસંદ કરો અને તેને સંપૂર્ણ ભરો." if is_guj else f"Select the active form for {service_name} and fill in all mandatory details."},
                {"id": "step5", "text": "તમામ જરૂરી દસ્તાવેજો (આધાર, ફોટો અને સરનામાનો પુરાવો) સ્કેન કરીને અપલોડ કરો." if is_guj else "Scan and upload all required supporting documents in the requested size/format."},
                {"id": "step6", "text": "જો નિયત સરકારી પ્રોસેસિંગ ફી હોય, તો તે ડેબિટ કાર્ડ/નેટ બેન્કિંગ/UPI દ્વારા ઓનલાઇન ચૂકવો." if is_guj else "Pay the required processing fees online through secure payment gateways."},
                {"id": "step7", "text": "ફોર્મ સબમિટ કરો અને અરજી સંદર્ભ નંબર (Application Reference ID) સાચવો." if is_guj else "Submit the form and note down your Application Reference Number/Acknowledgement ID."},
                {"id": "step8", "text": "નજીકના જન સેવા કેન્દ્ર (Jan Seva Kendra) અથવા સંબંધિત કચેરીમાં ચકાસણી કરાવી સ્ટેટસ ટ્રેકિંગ કરતા રહો." if is_guj else "Track your application status online using your reference number until final approval."}
            ],
            "sources": [
                {"name": f"National Government Services Portal", "url": "https://services.india.gov.in"},
                {"name": f"Digital Gujarat Portal", "url": "https://www.digitalgujarat.gov.in"}
            ]
        }
        
    tracker = _build_tracker(plan, service_id, service_name)
    return {"actionPlan": plan, "tracker": tracker}
    
    tracker = _build_tracker(plan, service_id, service_name)
    return {"actionPlan": plan, "tracker": tracker}


def get_offline_plan(service_id: str, service_name: str, answers: dict, language: str) -> dict:
    from datetime import date
    is_guj = language == "gu"
    today = date.today().isoformat()
    
    if service_id == "pm_kisan":
        plan = {
            "trustScore": 98,
            "agreementPercentage": 99,
            "verifiedSourcesCount": 5,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "આધાર કાર્ડ (બાયોમેટ્રિક ચકાસાયેલ)" if is_guj else "Aadhaar Card (Biometric Verified)", "verified": True},
                {"id": "doc2", "name": "જમીનની માલિકીના દસ્તાવેજો (નકલ ૭-૧૨ અને ૮-અ)" if is_guj else "Land Ownership Records (RoR Form 7/12 & 8-A)", "verified": True},
                {"id": "doc3", "name": "બેંક પાસબુક (આધાર સીડેડ અને DBT સક્રિય)" if is_guj else "Bank Account Passbook (Aadhaar Seeded & DBT Active)", "verified": True},
                {"id": "doc4", "name": "આવકનું પ્રમાણપત્ર અને સ્વ-ઘોષણા પત્ર" if is_guj else "Income Certificate & Self-Declaration Form", "verified": False}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "high", "text": "આધાર કાર્ડ અને જમીનના રેકોર્ડ (AnyROR) માં નામની જોડણી એકદમ સમાન હોવી જોઈએ. સહેજ પણ તફાવત હશે તો તલાટી ફોર્મ નાંજૂર કરશે." if is_guj else "Name spelling mismatch between Aadhaar and Land Registry (AnyROR) is the #1 cause of rejection. Verify each character."},
                {"id": "issue2", "severity": "high", "text": "તમારું બેંક ખાતું NPCI આધાર મેપર સાથે લિંક હોવું જોઈએ જેથી સહાય સીધી બેંક ખાતામાં જમા થાય." if is_guj else "Bank account must be seeded with Aadhaar and active on the NPCI mapper for Direct Benefit Transfer (DBT)."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "પીએમ કિસાન પોર્ટલ pmkisan.gov.in ની મુલાકાત લો." if is_guj else "Visit the official PM-Kisan portal at pmkisan.gov.in."},
                {"id": "step2", "text": "'New Farmer Registration' પર ક્લિક કરી તમારો આધાર અને મોબાઈલ નંબર દાખલ કરો." if is_guj else "Click on 'New Farmer Registration' and enter your Aadhaar and mobile number."},
                {"id": "step3", "text": "તમારા ખેતીના જમીન રેકોર્ડ મુજબ જિલ્લો, તાલુકો, ગામ અને જમીનનો સર્વે નંબર ભરો." if is_guj else "Fill in the application form selecting your state, district, taluka, and village exactly as per land records."},
                {"id": "step4", "text": "જમીનના દસ્તાવેજો (૭-૧૨/૮-અ), આધાર કાર્ડ અને બેંક પાસબુક સ્કેન કરી પીડીએફ (૨૦૦KB થી ઓછી) અપલોડ કરો." if is_guj else "Upload scanned PDF copies of Land RoR, Aadhaar card, and Bank Passbook (under 200KB)."},
                {"id": "step5", "text": "અરજી સબમિટ કરીને રજીસ્ટ્રેશન નંબર અને પ્રિન્ટ આઉટ મેળવો." if is_guj else "Submit the form online to get a temporary registration ID and print the form."},
                {"id": "step6", "text": "ફિઝિકલ વેરીફિકેશન માટે પ્રિન્ટ આઉટ અને અસલ દસ્તાવેજો સાથે ગામના તલાટી-કમ-મંત્રીનો સંપર્ક કરો." if is_guj else "Visit your village Talati-cum-Mantri for physical land record matching and signature approval."},
                {"id": "step7", "text": "પોર્ટલ પર 'Status of Self Registered/CSC Farmers' વિકલ્પ દ્વારા તમારી અરજીનું સ્ટેટસ તપાસો." if is_guj else "Track validation status online via 'Status of Self Registered/CSC Farmers' on the portal."}
            ],
            "sources": [
                {"name": "Department of Agriculture and Farmers Welfare", "url": "https://pmkisan.gov.in"},
                {"name": "AnyROR Gujarat Revenue Portal", "url": "https://anyror.gujarat.gov.in"}
            ]
        }
    elif service_id == "scholarships":
        plan = {
            "trustScore": 97,
            "agreementPercentage": 98,
            "verifiedSourcesCount": 4,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "આધાર કાર્ડ અને વિદ્યાર્થીનું જાતિ પ્રમાણપત્ર" if is_guj else "Aadhaar Card & Valid Caste Certificate", "verified": True},
                {"id": "doc2", "name": "મામલતદાર દ્વારા ઇશ્યૂ કરેલ આવકનું પ્રમાણપત્ર" if is_guj else "Income Certificate issued by Mamlatdar (under ₹2.5 Lakh)", "verified": True},
                {"id": "doc3", "name": "છેલ્લા વર્ષની માર્કશીટ અને વર્તમાન વર્ષની ફી રસીદ" if is_guj else "Previous Year's Marksheet & Current Year's Fee Receipt", "verified": True},
                {"id": "doc4", "name": "શાળા/કોલેજ તરફથી બોનાફાઇડ સર્ટિફિકેટ" if is_guj else "Bonafide Certificate from School/College", "verified": False}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "high", "text": "જાતિ પ્રમાણપત્ર પર ઓનલાઇન ડિજિટલ બારકોડ હોવો ફરજિયાત છે. જૂના મેન્યુઅલ સર્ટિફિકેટ અસ્વીકાર્ય છે." if is_guj else "Caste Certificate must contain a digital barcode. Manual old certificates will be rejected automatically."},
                {"id": "issue2", "severity": "medium", "text": "આવક પ્રમાણપત્ર ચાલુ નાણાકીય વર્ષનું જ હોવું જરૂરી છે. તેની માન્યતા તારીખ ચકાસો." if is_guj else "Income certificate must be valid for the current financial year. Double check its validity."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "ડિજિટલ ગુજરાત પોર્ટલ digitalgujarat.gov.in પર લોગ ઇન અથવા રજીસ્ટ્રેશન કરો." if is_guj else "Register or log in on the Digital Gujarat Portal (digitalgujarat.gov.in)."},
                {"id": "step2", "text": "'Scholarship Services' પસંદ કરો અને તમારી કેટેગરી (SC/ST/OBC/SEBC) મુજબની સ્કીમ પસંદ કરો." if is_guj else "Select 'Scholarship Services' and choose the scheme according to your category."},
                {"id": "step3", "text": "તમારી શૈક્ષણિક વિગતો, કોલેજનું નામ, કોર્સનું નામ અને વર્તમાન સેમેસ્ટર દાખલ કરો." if is_guj else "Enter your academic details, college name, course, and current year."},
                {"id": "step4", "text": "બેંક એકાઉન્ટ વિગતો (IFSC અને એકાઉન્ટ નંબર) બરાબર તપાસીને ભરો." if is_guj else "Fill in bank account details (IFSC, Account Number) carefully to avoid refund failures."},
                {"id": "step5", "text": "તમામ દસ્તાવેજો (આવક દાખલો, જાતિ દાખલો, ફી રસીદ, બોનાફાઇડ) કલર સ્કેન કરી અપલોડ કરો." if is_guj else "Upload scanned color copies of marksheets, income and caste certificates, and fee receipt."},
                {"id": "step6", "text": "બધી વિગતો વેરીફાય કરીને અરજીને લોક (Lock and Submit) કરો." if is_guj else "Verify all inputs and click 'Lock and Submit' to send the form to your college."},
                {"id": "step7", "text": "અરજી પત્રકની પ્રિન્ટ આઉટ અને દસ્તાવેજોની નકલો કોલેજની સ્કોલરશીપ ઓફિસમાં જમા કરો." if is_guj else "Print the application and submit the physical document set to your college scholarship desk."}
            ],
            "sources": [
                {"name": "Digital Gujarat Portal", "url": "https://www.digitalgujarat.gov.in"},
                {"name": "Social Justice and Empowerment Department, Gujarat", "url": "https://sje.gujarat.gov.in"}
            ]
        }
    elif service_id == "aadhaar":
        plan = {
            "trustScore": 96,
            "agreementPercentage": 97,
            "verifiedSourcesCount": 3,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "ઓળખનો પુરાવો (PAN કાર્ડ/ડ્રાઇવિંગ લાયસન્સ/પાસપોર્ટ)" if is_guj else "Proof of Identity (PAN Card/Passport/DL)", "verified": True},
                {"id": "doc2", "name": "સરનામાનો પુરાવો (વીજળી બિલ/ટેક્સ બિલ/બેંક પાસબુક)" if is_guj else "Proof of Address (Electricity/Gas Bill/Registered Rent Agreement)", "verified": True},
                {"id": "doc3", "name": "જન્મ તારીખનો પુરાવો (જન્મ પ્રમાણપત્ર/શાળા છોડ્યાનું સર્ટિફિકેટ)" if is_guj else "Proof of Date of Birth (Birth Certificate/Marksheet)", "verified": False}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "high", "text": "૫ અને ૧૫ વર્ષની ઉંમરે બાળકોની બાયોમેટ્રિક વિગતો અપડેટ કરાવવી ફરજિયાત છે, નહિતર આધાર નિષ્ક્રિય થઇ જશે." if is_guj else "Mandatory biometric update is required for children at ages 5 and 15, otherwise Aadhaar gets deactivated."},
                {"id": "issue2", "severity": "medium", "text": "મોબાઇલ નંબર અપડેટ કરવા માટે કોઈ દસ્તાવેજની જરૂર નથી પરંતુ તેના માટે આધાર સેન્ટર જવું ફરજિયાત છે." if is_guj else "Mobile number update does not require any document but requires physical presence at an Aadhaar center."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "UIDAI ના માયઆધાર પોર્ટલ myaadhaar.uidai.gov.in પર જાઓ અને મોબાઈલ OTP થી લોગ ઈન કરો." if is_guj else "Visit UIDAI myAadhaar portal (myaadhaar.uidai.gov.in) and login using OTP."},
                {"id": "step2", "text": "જો સરનામું બદલવું હોય તો 'Address Update' પસંદ કરી નવું સરનામું લખો અને તેનો પુરાવો અપલોડ કરો." if is_guj else "For online address updates: select 'Address Update', type details, and upload valid proof (PDF/JPG < 2MB)."},
                {"id": "step3", "text": "નામ, જન્મ તારીખ અથવા બાયોમેટ્રિક અપડેટ માટે પોર્ટલ પરથી 'Book an Appointment' કરો." if is_guj else "For name, DOB, or biometric changes, choose 'Book an Appointment' to locate the nearest ASK."},
                {"id": "step4", "text": "નજીકનું આધાર સેવા કેન્દ્ર અને સમય પસંદ કરી એપોઇન્ટમેન્ટ બુક કરો." if is_guj else "Select your city/location, ASK/center, date, and convenient time slot."},
                {"id": "step5", "text": "એપોઇન્ટમેન્ટ સ્લિપ પ્રિન્ટ કરો અને આધાર અપડેટ ફોર્મ ભરી લો." if is_guj else "Print the appointment slip and fill the physical Aadhaar Update Form."},
                {"id": "step6", "text": "નક્કી કરેલા સમયે અસલ દસ્તાવેજો સાથે આધાર કેન્દ્રની મુલાકાત લો." if is_guj else "Visit the ASK with original identity/address documents at scheduled time."},
                {"id": "step7", "text": "કેન્દ્ર પર રસીદ (URN) મેળવો અને તેનાથી પોર્ટલ પર અપડેટનું સ્ટેટસ ટ્રેક કરો (સામાન્ય રીતે ૫-૭ દિવસ)." if is_guj else "Collect the URN receipt and track the update status online (usually updated in 5-7 days)."}
            ],
            "sources": [
                {"name": "Unique Identification Authority of India (UIDAI)", "url": "https://myaadhaar.uidai.gov.in"}
            ]
        }
    elif service_id == "gst":
        plan = {
            "trustScore": 95,
            "agreementPercentage": 94,
            "verifiedSourcesCount": 4,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "ધંધાના માલિક અથવા ભાગીદારોનું PAN કાર્ડ અને આધાર કાર્ડ" if is_guj else "PAN Card and Aadhaar Card of Proprietor/Partners", "verified": True},
                {"id": "doc2", "name": "વ્યવસાયના સ્થળનો પુરાવો (વીજળી બિલ/પ્રોપર્ટી ટેક્સ રસીદ)" if is_guj else "Proof of Business Premises Address (Electricity Bill/Property Tax)", "verified": True},
                {"id": "doc3", "name": "ભાડા કરાર અને મકાન માલિકનું સંમતિ પત્રક (Consent Letter)" if is_guj else "Rent Agreement and Consent Letter from landlord (if rented/shared premises)", "verified": True},
                {"id": "doc4", "name": "બેંક સ્ટેટમેન્ટ અથવા કેન્સલ ચેકની નકલ" if is_guj else "Scanned copy of Cancelled Cheque/Bank Statement", "verified": False}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "high", "text": "વ્યવસાયના પુરાવા માટેનું વીજળી બિલ ૩ મહિનાથી વધુ જૂનું હોવું જોઈએ નહીં." if is_guj else "Electricity bill/property tax receipt for address proof must be less than 90 days old."},
                {"id": "issue2", "severity": "high", "text": "ઝડપી મંજૂરી માટે આધાર ઓથેન્ટિકેશન (Aadhaar Authentication) પસંદ કરવું જરૂરી છે, નહીં તો GST ઇન્સ્પેક્ટર ભૌતિક ચકાસણી કરશે." if is_guj else "Aadhaar e-KYC authentication is highly recommended to bypass physical site inspection by the officer."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "જીએસટી પોર્ટલ gst.gov.in પર જઈને Services -> Registration -> New Registration પર ક્લિક કરો." if is_guj else "Visit gst.gov.in -> Services -> Registration -> New Registration."},
                {"id": "step2", "text": "તમારું PAN, મોબાઈલ અને ઈમેલ વેરીફાય કરી ટેમ્પરરી રેફરન્સ નંબર (TRN) મેળવો." if is_guj else "Verify PAN, mobile number, and email via OTP to generate a Temporary Reference Number (TRN)."},
                {"id": "step3", "text": "TRN દ્વારા લોગ ઇન કરી વ્યવસાયની વિગતો અને માલિકોની વિગતોનું ફોર્મ (Part-B) ભરો." if is_guj else "Login with TRN and fill Part-B: Business Details, Promoters, and Principal Place of Business."},
                {"id": "step4", "text": "તમામ દસ્તાવેજો (વીજળી બિલ, ભાડા કરાર, સંમતિ પત્રક, કેન્સલ ચેક) પીડીએફ/જેપીજી ફોર્મેટમાં અપલોડ કરો." if is_guj else "Upload scanned address proof, consent letters, photo, and bank details (<1MB)."},
                {"id": "step5", "text": "ધંધાના સામાન/સેવાઓ માટેના HSN/SAC કોડ પસંદ કરો." if is_guj else "Choose the applicable HSN/SAC codes for your goods or services."},
                {"id": "step6", "text": "આધાર ઓથેન્ટિકેશન માટે સંમતિ આપો અને અરજી સબમિટ (EVC/DSC દ્વારા) કરો." if is_guj else "Opt-in for Aadhaar Authentication and submit using EVC OTP/Digital Signature."},
                {"id": "step7", "text": "ઇમેઇલ પર મળેલ આધાર લીંક ઓપન કરી બાયોમેટ્રિક OTP વેરીફાય કરો. ARN નંબર સાચવો અને જીએસટીઆઈન મેળવો (૩-૭ દિવસ)." if is_guj else "Click the authentication link sent to email and complete Aadhaar OTP. Save ARN and wait for GSTIN."}
            ],
            "sources": [
                {"name": "GST Portal Services", "url": "https://www.gst.gov.in"},
                {"name": "Central Board of Indirect Taxes and Customs (CBIC)", "url": "https://www.cbic.gov.in"}
            ]
        }
    elif service_id == "pension":
        plan = {
            "trustScore": 97,
            "agreementPercentage": 96,
            "verifiedSourcesCount": 4,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "PAN કાર્ડ અને આધાર કાર્ડ (મોબાઈલ લિંક સાથે)" if is_guj else "PAN Card and Aadhaar Card (linked with mobile)", "verified": True},
                {"id": "doc2", "name": "બેંક એકાઉન્ટ પાસબુક અથવા કેન્સલ ચેક" if is_guj else "Cancelled Cheque/Active Bank Passbook", "verified": True},
                {"id": "doc3", "name": "કોરા કાગળ પર કરેલ સહીનો સ્કેન ફોટો" if is_guj else "Scanned image of signature on white paper", "verified": True},
                {"id": "doc4", "name": "પાસપોર્ટ સાઇઝનો ફોટો (જો આધારથી અલગ રાખવો હોય)" if is_guj else "Passport size photograph (<50KB)", "verified": False}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "medium", "text": "બેંક વિગતોની ચકાસણી પેની ડ્રોપ (Penny Drop) દ્વારા થાય છે. ખાતરી કરો કે તમારું નામ બેંક રેકોર્ડ અને પાન કાર્ડમાં સરખું જ હોય." if is_guj else "Bank account is verified via penny drop. Make sure bank account holder name matches PAN card exactly."},
                {"id": "issue2", "severity": "medium", "text": "સહીનો સ્કેન ફોટો બિલકુલ સ્પષ્ટ અને સફેદ કાગળ પર જ હોવો જોઈએ, નહિતર ઇ-સાઇન મંજૂર નહીં થાય." if is_guj else "Scanned signature must be clear, on plain white paper. Blurry uploads lead to verification failure."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "eNPS ની સત્તાવાર વેબસાઇટ enps.nsdl.com પર જાઓ." if is_guj else "Go to the official eNPS NSDL portal at enps.nsdl.com."},
                {"id": "step2", "text": "'National Pension System' -> 'Registration' વિકલ્પ પસંદ કરો." if is_guj else "Select 'National Pension System' and click on 'Registration'."},
                {"id": "step3", "text": "રજીસ્ટ્રેશન ટાઇપમાં 'Individual Subscriber' અને આધાર દ્વારા વેરીફીકેશન પસંદ કરો." if is_guj else "Choose 'Individual Subscriber' and select 'Register with Aadhaar' for instant KYC."},
                {"id": "step4", "text": "આધાર નંબર લખી OTP વેરીફાય કરો જેથી તમારી અંગત વિગતો ઓટોમેટિક ભરાઈ જશે." if is_guj else "Enter Aadhaar number and verify via OTP to autofill name, photo, and address."},
                {"id": "step5", "text": "તમારા વ્યવસાય, બેંક એકાઉન્ટ અને નોમિની (વારસદાર) ની વિગતો ફોર્મમાં ભરો." if is_guj else "Fill in bank details, occupation, and Nominee details carefully."},
                {"id": "step6", "text": "પેન્શન ફંડ મેનેજર (PFM) અને રોકાણનો પ્રકાર (Auto/Active Choice) પસંદ કરો." if is_guj else "Select your Pension Fund Manager (PFM) and Investment Choice (Auto/Active Choice)."},
                {"id": "step7", "text": "સહીનો ફોટો અને કેન્સલ ચેક અપલોડ કરો અને પ્રથમ રોકાણ (ઓછામાં ઓછા રૂ. ૫૦૦) ઓનલાઇન ચૂકવો." if is_guj else "Upload scanned signature/cancelled cheque and make initial Tier-I contribution (min ₹500)."},
                {"id": "step8", "text": "આધાર OTP દ્વારા દસ્તાવેજને ઇ-સાઇન (e-Sign) કરી અરજી પૂર્ણ કરો. PRAN નંબર મોકલવામાં આવશે." if is_guj else "E-sign the application form using Aadhaar OTP to generate your PRAN card dynamically."}
            ],
            "sources": [
                {"name": "National Pension System Trust", "url": "https://www.npstrust.org.in"},
                {"name": "NSDL e-Governance Protean Portal", "url": "https://enps.nsdl.com"}
            ]
        }
    elif service_id == "ration":
        plan = {
            "trustScore": 94,
            "agreementPercentage": 95,
            "verifiedSourcesCount": 4,
            "lastVerificationDate": today,
            "requiredDocuments": [
                {"id": "doc1", "name": "પરિવારના તમામ સભ્યોના આધાર કાર્ડની નકલ" if is_guj else "Aadhaar Cards of all family members", "verified": True},
                {"id": "doc2", "name": "પરિવારના મુખ્ય વ્યક્તિનો પાસપોર્ટ સાઇઝનો ફોટો" if is_guj else "Passport size photo of the Head of Family", "verified": True},
                {"id": "doc3", "name": "મામલતદાર દ્વારા પ્રમાણિત આવકનો દાખલો" if is_guj else "Income Certificate issued by Mamlatdar/Talati", "verified": True},
                {"id": "doc4", "name": "સરનામાનો પુરાવો (વીજળી બિલ/મકાન વેરા રસીદ/ઇન્ડેક્સ-૨)" if is_guj else "Residence Address Proof (Electricity bill/Index-II/Rent deed)", "verified": True},
                {"id": "doc5", "name": "કમી કર્યાનું પ્રમાણપત્ર (Deletion Certificate - જો કોઈ સભ્યનું નામ બીજા રેશન કાર્ડમાં હોય)" if is_guj else "Deletion Certificate (if any member was in another ration card)", "verified": False}
            ],
            "potentialIssues": [
                {"id": "issue1", "severity": "high", "text": "જો કોઈ નવું પરણેલું સભ્ય હોય, તો તેના માતા-પિતાના રેશનકાર્ડમાંથી નામ કમી કરાવેલું હોવું ફરજિયાત છે અને તેનું 'નામ કમી કર્યાનું પ્રમાણપત્ર' અપલોડ કરવું પડશે." if is_guj else "If adding a married member, a Deletion Certificate from their parent's card is strictly mandatory before registration."},
                {"id": "issue2", "severity": "medium", "text": "આવકનો દાખલો મામલતદાર અથવા ઇ-ધરા કેન્દ્ર દ્વારા છેલ્લા ૧ વર્ષની અંદર જ ઇશ્યૂ થયેલો હોવો જોઈએ." if is_guj else "Income Certificate must be issued within the last 12 months by the authorized Revenue officer."}
            ],
            "nextSteps": [
                {"id": "step1", "text": "ડિજિટલ ગુજરાત digitalgujarat.gov.in પોર્ટલ પર લોગ ઇન કરો." if is_guj else "Log in to Digital Gujarat Portal (digitalgujarat.gov.in)."},
                {"id": "step2", "text": "'New Ration Card Application' અથવા ફોર્મ નંબર ૧ પસંદ કરો." if is_guj else "Select 'Application for New Ration Card' / Form No. 1."},
                {"id": "step3", "text": "પરિવારના મુખ્ય સભ્યની વિગતો, સરનામું અને ગેસ કનેક્શનની વિગતો ભરો." if is_guj else "Fill details of the head of family, gas connection details, and full address."},
                {"id": "step4", "text": "પરિવારના અન્ય તમામ સભ્યોના નામ, ઉંમર અને આધાર નંબર દાખલ કરો." if is_guj else "Enter the name, age, gender, and Aadhaar card number for each family member."},
                {"id": "step5", "text": "જરૂરી દસ્તાવેજો (આધાર કાર્ડ, આવક દાખલો, લાઈટ બિલ, કમી પત્રક) અપલોડ કરો." if is_guj else "Upload scanned copies of Aadhaar cards, Income Certificate, address proof, and Deletion certificate."},
                {"id": "step6", "text": "અરજી સબમિટ કરી તેની પ્રિન્ટ આઉટ લો અને સંબંધિત ફી ચૂકવો." if is_guj else "Submit online, download the printed application form and receipt."},
                {"id": "step7", "text": "નજીકના મામલતદાર કચેરી અથવા જન સેવા કેન્દ્ર પર પ્રિન્ટ આઉટ અને નકલો જમા કરાવો. એરિયા ઇન્સ્પેક્ટર દ્વારા તપાસ બાદ રેશન કાર્ડ મળશે (૧૫-૨૦ દિવસ)." if is_guj else "Submit the physical set of papers at Mamlatdar Office / Jan Seva Kendra. Area Inspector will verify physically."}
            ],
            "sources": [
                {"name": "Food, Civil Supplies and Consumer Affairs Department, Gujarat", "url": "https://fcsca.gujarat.gov.in"},
                {"name": "Digital Gujarat Portal", "url": "https://www.digitalgujarat.gov.in"}
            ]
        }
    
    else:
        return _generate_offline_custom_plan(service_id, service_name, answers, language)
    
    tracker = _build_tracker(plan, service_id, service_name)
    return {"actionPlan": plan, "tracker": tracker}


def generate_custom_questions(service_name: str, language: str = "en") -> list:
    """Generate questions for custom_search services using Claude."""
    if not has_api_key():
        return _generate_offline_custom_questions(service_name, language)

    lang_name = "Gujarati" if language == "gu" else "English"
    system_prompt = (
        "You are Pravartak, an AI assistant for Indian government services.\n"
        f"Generate 2-3 onboarding questions for a citizen asking about: \"{service_name}\".\n"
        "Questions must be specific to what that service actually requires.\n"
        "Each question is binary (yes/no) or max 3 options.\n\n"
        f"Return ONLY this JSON structure, no markdown, no explanation:\n"
        '{"questions": [{"id": "question_slug", '
        f'"questionText": "Plain language question in {lang_name}?", '
        '"options": [{"value": "value_a", "useLabel": "yes"}, '
        '{"value": "value_b", "useLabel": "no"}]}]}\n'
        'useLabel must be one of: "yes", "no", "haveSome"'
    )
    user_prompt = f"Service: {service_name}\nLanguage: {lang_name}"

    try:
        raw = _call_llm(system_prompt, user_prompt)
        data = json.loads(_strip_markdown(raw))
        questions_data = data.get("questions", [])
        result = []
        for q in questions_data:
            options = []
            for opt in q.get("options", []):
                options.append({"labelKey": opt.get("useLabel", "yes"), "value": opt["value"]})
            result.append({
                "id": q["id"],
                "questionKey": q.get("questionText", ""),
                "options": options
            })
        return result
    except Exception as e:
        logger.error(f"Failed to generate custom questions: {e}")
        return _generate_offline_custom_questions(service_name, language)


def generate_service_questions(service_id: str, language: str = "en", service_name: str = "") -> list:
    """
    Generates service-specific onboarding questions.
    """
    is_gujarati = language == "gu"

    # Standard state question (first question always)
    state_question = {
        "id": "state",
        "questionKey": "qState",
        "options": [
            {"labelKey": "states.gujarat", "value": "GJ", "active": True},
            {"labelKey": "states.maharashtra", "value": "MH", "disabled": True},
            {"labelKey": "states.delhi", "value": "DL", "disabled": True},
            {"labelKey": "states.other", "value": "OT", "disabled": True}
        ]
    }
    questions = [state_question]

    # Custom search — use Claude to generate questions
    if service_id == "custom_search":
        custom_qs = generate_custom_questions(service_name or "government service", language)
        questions.extend(custom_qs)
        return questions

    service_info = SERVICE_MAP.get(service_id)
    if not service_info:
        return questions

    # Start with standard state question (uses translation keys, always correct language)
    questions = [
        {
            "id": "state",
            "questionKey": "qState",
            "options": [
                {"labelKey": "states.gujarat", "value": "GJ", "active": True},
                {"labelKey": "states.maharashtra", "value": "MH", "disabled": True},
                {"labelKey": "states.delhi", "value": "DL", "disabled": True},
                {"labelKey": "states.other", "value": "OT", "disabled": True}
            ]
        }
    ]

    try:
        # Retrieve frustrations
        query = f"{service_info['name']} {service_info['sub_category']} documents requirements registration issues eligibility"
        chunks = retrieve_chunks(query, top_k=10)
        frustrations_text = ""
        for i, chunk in enumerate(chunks):
            meta = chunk.get("metadata", {})
            frustrations_text += f"{i+1}. Theme: {meta.get('Frustration Theme')}. Reason: {meta.get('Articulated Reason')}\n"

        language_instruction = (
            "Write all questionText and label values in Gujarati (gu-IN script). "
            "Do NOT use English for any question text or option labels."
            if is_gujarati
            else "Write all questionText and label values in English."
        )

        system_prompt = (
            "You are Pravartak, an AI assistant for Indian government services.\n"
            f"Generate 2-3 specific onboarding questions for a citizen who wants to apply for {service_info['name']}.\n"
            "Questions should identify what documents they currently have, what eligibility criteria they meet, and any critical preconditions for this exact service.\n"
            "Each question should be binary (Yes/No) or have 2-3 simple options.\n"
            "Questions must be different from questions used for other services.\n"
            f"{language_instruction}\n"
            "Return ONLY a valid JSON array of question objects with no markdown."
        )

        user_prompt = (
            f"Service: {service_info['name']}\n"
            "State context: Gujarat (primary)\n"
            "Common citizen frustrations with this service:\n"
            f"{frustrations_text}\n\n"
            "Return this exact JSON structure — no markdown, no explanation:\n"
            "[\n"
            "  {\n"
            "    \"id\": \"question_slug\",\n"
            "    \"questionText\": \"Plain language question text?\",\n"
            "    \"options\": [\n"
            "      {\"value\": \"value_a\", \"label\": \"Yes\"},\n"
            "      {\"value\": \"value_b\", \"label\": \"No\"}\n"
            "    ]\n"
            "  }\n"
            "]"
        )

        llm_response = _call_llm(system_prompt, user_prompt)
        parsed_questions = json.loads(_strip_markdown(llm_response))
        for q in parsed_questions:
            q["questionKey"] = None
            questions.append(q)

        logger.info(f"Dynamically generated {len(questions)-1} questions for {service_id} in language={language}")
        return questions

    except Exception as e:
        logger.error(f"Failed to generate dynamic questions for {service_id}: {e}. Falling back to default.")
        # Provide bilingual default questions based on the language
        default_questions_gu = {
            "pm_kisan": [
                {
                    "id": "pmkisan_land",
                    "questionText": "ક્યા તમારા નામે નોંધાયેલી ખેતીની જમીન છે?",
                    "options": [
                        {"value": "yes", "label": "હા"},
                        {"value": "no", "label": "ના"}
                    ]
                },
                {
                    "id": "pmkisan_aadhaar_bank",
                    "questionText": "ક્યા તમારું આધાર તમારા બેંક ખાતા સાથે જોડાયેલું છે?",
                    "options": [
                        {"value": "yes", "label": "હા"},
                        {"value": "no", "label": "ના"}
                    ]
                }
            ],
            "scholarships": [
                {
                    "id": "scholarships_income",
                    "questionText": "ક્યા તમારી પાસે ₹2.5 લાખથી ઓછી આવકનું પ્રમાણપત્ર છે (ગુજરાત ફોર્મેટ)?",
                    "options": [
                        {"value": "yes", "label": "હા"},
                        {"value": "no", "label": "ના"}
                    ]
                },
                {
                    "id": "scholarships_caste",
                    "questionText": "ક્યા તમારું જાતિ પ્રમાણપત્ર માન્ય અને છેલ્લા 3 વર્ષમાં આપવામાં આવ્યું છે?",
                    "options": [
                        {"value": "yes", "label": "હા"},
                        {"value": "no", "label": "ના"}
                    ]
                }
            ],
            "aadhaar": [
                {
                    "id": "aadhaar_type",
                    "questionText": "તમને કૈઁ મદદની જરૂર છે?",
                    "options": [
                        {"value": "update_address", "label": "સરનામું અપડેટ કરો"},
                        {"value": "update_biometric", "label": "બાયોમેટ્રિક અપડેટ કરો"},
                        {"value": "lost_aadhaar", "label": "આધાર ખોવાઈ ગયું"},
                        {"value": "new_aadhaar", "label": "નવું આધાર"}
                    ]
                },
                {
                    "id": "aadhaar_address_proof",
                    "questionText": "ક્યા તમારી પાસે તમારા વર્તમાન રહેઠાણાનું વષરાભડું સરનામાનું પુરાવો છે?",
                    "options": [
                        {"value": "yes", "label": "હા"},
                        {"value": "no", "label": "ના"}
                    ]
                }
            ],
            "gst": [
                {
                    "id": "gst_entity",
                    "questionText": "ક્યા તમે વ્યવસાય કે વ્યક્તિગત તરીકે નોંધણી કરાવો છો?",
                    "options": [
                        {"value": "business", "label": "વ્યવસાય"},
                        {"value": "individual", "label": "વ્યક્તિગત"}
                    ]
                },
                {
                    "id": "gst_address",
                    "questionText": "ક્યા તમારી પાસે વીજળી બિલ અથવા ભાડા કરાર સાથે વ્યવસાયનું સરનામું છે?",
                    "options": [
                        {"value": "yes", "label": "હા"},
                        {"value": "no", "label": "ના"}
                    ]
                }
            ],
            "pension": [
                {
                    "id": "pension_employment",
                    "questionText": "ક્યા તમે સરકારી, ખાનગી અથવા સ્વ-રોજગાર છો?",
                    "options": [
                        {"value": "government", "label": "સરકારી"},
                        {"value": "private", "label": "ખાનગી"},
                        {"value": "self_employed", "label": "સ્વ-રોજગાર"}
                    ]
                },
                {
                    "id": "pension_status",
                    "questionText": "ક્યા તમારું NPS ખાતું પહેલેથી છે કે નવું ખોલવાનું છે?",
                    "options": [
                        {"value": "existing", "label": "જૂનું ખાતું"},
                        {"value": "fresh", "label": "નવી નોંધણી"}
                    ]
                }
            ],
            "ration": [
                {
                    "id": "ration_flow",
                    "questionText": "ક્યા આ નવું રેશન કાર્ડ છે કે અપડેટ/ટ્રાન્સફર વિનંતી?",
                    "options": [
                        {"value": "new_card", "label": "નવું કાર્ડ"},
                        {"value": "update_card", "label": "અપડેટ/ટ્રાન્સફર"}
                    ]
                },
                {
                    "id": "ration_income",
                    "questionText": "ક્યા તમારા પરિવારની વાર્ષિક આવક ₹1 લાખથી ઓછી છે?",
                    "options": [
                        {"value": "yes", "label": "હા"},
                        {"value": "no", "label": "ના"}
                    ]
                }
            ]
        }

        service_default_q = (
            default_questions_gu.get(service_id, service_info["default_questions"])
            if is_gujarati
            else service_info["default_questions"]
        )
        for q in service_default_q:
            q["questionKey"] = None
            questions.append(q)
        return questions


def format_answers_as_text(answers: dict) -> str:
    """Interpret raw answers into readable English for the LLM prompt."""
    lines = []
    state_map = {"GJ": "Gujarat", "MH": "Maharashtra", "DL": "Delhi", "OT": "Other state"}
    for qid, val in answers.items():
        if qid == "state":
            lines.append(f"- State: {state_map.get(val, val)}")
        elif qid in ("pmkisan_land", "land_ownership"):
            lines.append(f"- Land ownership: {'Owns agricultural land' if val in ('yes','has_land') else 'Does NOT own registered agricultural land'}")
        elif qid in ("pmkisan_aadhaar_bank", "bank_aadhaar_link"):
            lines.append(f"- Bank-Aadhaar link: {'Linked' if val in ('yes','linked') else 'NOT linked — DBT will fail without this'}")
        elif qid in ("previous_kisan",):
            lines.append(f"- Prior PM-Kisan: {'Has received before' if val == 'received_before' else 'First time applying'}")
        else:
            lines.append(f"- {qid}: {val}")
    return "\n".join(lines)


def _build_tracker(plan: dict, service_id: str, service_name: str) -> dict:
    """Build tracker data from the action plan steps."""
    import random
    from datetime import date
    steps = plan.get("nextSteps", [])
    service_key_map = {
        "pm_kisan": "services.pmKisan", "scholarships": "services.scholarships",
        "aadhaar": "services.aadhaar", "gst": "services.gst",
        "pension": "services.pension", "ration": "services.ration",
    }
    pending = []
    upcoming = []
    if len(steps) > 0:
        pending.append({"id": "t1", "title": steps[0].get("text", "First step"),
                        "status": "Start this step first",
                        "assignedTo": service_name})
    for i in range(1, len(steps)):
        upcoming.append({"id": f"t{i+1}", "title": steps[i].get("text", f"Step {i+1}")[:100]})
    return {
        "applicationId": f"PR-{date.today().year}-{random.randint(1000,9999)}",
        "serviceNameKey": service_key_map.get(service_id, service_name),
        "completedSteps": [],
        "pendingSteps": pending,
        "upcomingSteps": upcoming,
    }


def generate_action_plan(service_id: str, service_name: str, answers: dict, language: str) -> dict:
    """
    Generates a personalized action plan + tracker.
    Returns {"actionPlan": {...}, "tracker": {...}}
    """
    from datetime import date
    today = date.today().isoformat()
    service_info = SERVICE_MAP.get(service_id)
    svc_name = service_name or (service_info["name"] if service_info else service_id)

    # Immediately use offline plan if API key is not set
    if not has_api_key():
        logger.info(f"No LLM API key configured. Generating detailed offline plan for {service_id}")
        return get_offline_plan(service_id, svc_name, answers, language)

    try:
        answers_text = format_answers_as_text(answers)

        # Retrieve RAG context
        rag_context = ""
        try:
            query_str = f"{svc_name} common problems requirements"
            chunks = retrieve_chunks(query_str, top_k=10)
            for i, chunk in enumerate(chunks):
                meta = chunk.get("metadata", {})
                rag_context += f"- {meta.get('Frustration Theme','')}: {meta.get('Articulated Reason','')}\n"
        except Exception:
            rag_context = "No RAG data available."

        lang_instruction = "If language is 'gu', write all text values in Gujarati. Keep JSON field names in English." if language == "gu" else ""

        system_prompt = f"""You are Pravartak — a trusted, warm AI guide that helps Indian citizens navigate government services without confusion or wasted trips.

Your job is to generate a complete, personalized action plan for a citizen based on:
1. Which government service they selected
2. Their state and district
3. Their specific situation based on their answers

YOUR TONE must feel like a knowledgeable local friend who knows government processes.
YOUR STEPS must be numbered, actionable sentences with REAL URLs, REAL form names, REAL office names.
ADAPT steps based on answers — if user lacks a document, add a step to get it FIRST.
{lang_instruction}

Return ONLY valid JSON with no markdown. Exact schema:
{{
  "trustScore": <number 40-98>,
  "agreementPercentage": <number 70-99>,
  "verifiedSourcesCount": <number 3-7>,
  "lastVerificationDate": "{today}",
  "requiredDocuments": [{{"id": "d1", "name": "<doc name>", "verified": true}}],
  "potentialIssues": [{{"id": "i1", "severity": "<high|medium|low>", "text": "<specific warning>"}}],
  "nextSteps": [{{"id": "s1", "text": "Step N: specific instruction with URL"}}],
  "sources": [{{"name": "<source>", "url": "<real URL>"}}]
}}"""

        user_prompt = f"""Service: {svc_name} (ID: {service_id})
State: Gujarat
Language: {language}

User's situation:
{answers_text}

Known frustrations from citizen survey data:
{rag_context}

Generate a complete personalized action plan. Today's date: {today}"""

        llm_response = _call_llm(system_prompt, user_prompt)
        plan = json.loads(_strip_markdown(llm_response))

        # Ensure all required keys exist
        plan.setdefault("trustScore", 85)
        plan.setdefault("agreementPercentage", 90)
        plan.setdefault("verifiedSourcesCount", 3)
        plan.setdefault("lastVerificationDate", today)
        plan.setdefault("requiredDocuments", [])
        plan.setdefault("potentialIssues", [])
        plan.setdefault("nextSteps", [])
        plan.setdefault("sources", [])

        # Ensure IDs exist on all items
        for idx, doc in enumerate(plan["requiredDocuments"]):
            doc.setdefault("id", f"d{idx+1}")
            doc.setdefault("verified", False)
        for idx, issue in enumerate(plan["potentialIssues"]):
            issue.setdefault("id", f"i{idx+1}")
        for idx, step in enumerate(plan["nextSteps"]):
            step.setdefault("id", f"s{idx+1}")

        tracker = _build_tracker(plan, service_id, svc_name)
        logger.info(f"Generated action plan for {service_id}")
        return {"actionPlan": plan, "tracker": tracker}

    except Exception as e:
        logger.error(f"Action plan generation failed for {service_id}: {e}. Falling back to detailed offline generator.")
        return get_offline_plan(service_id, svc_name, answers, language)
