import re
import sqlite3
from werkzeug.security import generate_password_hash
from config import Config
from database.db import init_db, _connect


def slugify(value: str) -> str:
    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-")


SUBJECTS_DATA = [
    {
        "name": "Physics",
        "code": "PHY",
        "slug": "physics",
        "description": "Mechanics, thermal physics, oscillations, and waves for Class 11 JEE foundation.",
        "accent_color": "#38bdf8",
        "display_order": 1,
        "chapters": [
            "Units and Measurements",
            "Motion in a Straight Line",
            "Motion in a Plane",
            "Laws of Motion",
            "Work, Energy and Power",
            "System of Particles",
            "Rotational Motion",
            "Gravitation",
            "Mechanical Properties of Solids",
            "Mechanical Properties of Fluids",
            "Thermal Properties of Matter",
            "Thermodynamics",
            "Kinetic Theory",
            "Oscillations",
            "Waves",
        ],
    },
    {
        "name": "Chemistry",
        "code": "CHM",
        "slug": "chemistry",
        "description": "Physical, inorganic, and organic chemistry essentials built from first principles.",
        "accent_color": "#a78bfa",
        "display_order": 2,
        "chapters": [
            "Some Basic Concepts of Chemistry",
            "Structure of Atom",
            "Classification of Elements",
            "Chemical Bonding",
            "Chemical Thermodynamics",
            "Equilibrium",
            "Redox Reactions",
            "Organic Chemistry: Basic Principles",
            "Hydrocarbons",
        ],
    },
    {
        "name": "Mathematics",
        "code": "MTH",
        "slug": "mathematics",
        "description": "Algebra, trigonometry, coordinate geometry, calculus basics, and probability.",
        "accent_color": "#60a5fa",
        "display_order": 3,
        "chapters": [
            "Sets",
            "Relations and Functions",
            "Trigonometric Functions",
            "Complex Numbers",
            "Linear Inequalities",
            "Permutations and Combinations",
            "Binomial Theorem",
            "Sequences and Series",
            "Straight Lines",
            "Conic Sections",
            "Introduction to Three-Dimensional Geometry",
            "Limits and Derivatives",
            "Statistics",
            "Probability",
        ],
    },
]


SAMPLE_QUESTIONS = [
    # =========================== PHYSICS (14) ===========================
    {
        "subject": "Physics",
        "chapter": "Units and Measurements",
        "type": "single_mcq",
        "difficulty": "Easy",
        "statement": "Which of the following represents the dimensional formula of force?",
        "options": [
            ("A", "[M L T⁻¹]", False),
            ("B", "[M L T⁻²]", True),
            ("C", "[M L² T⁻²]", False),
            ("D", "[M L⁻¹ T⁻²]", False),
        ],
        "correct_answer": "B",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "By Newton's second law, Force = mass × acceleration. Mass has dimension [M] and acceleration has dimension [L T⁻²]. Therefore, [F] = [M L T⁻²].",
    },
    {
        "subject": "Physics",
        "chapter": "Motion in a Straight Line",
        "type": "numerical",
        "difficulty": "Easy",
        "statement": "A car starts from rest and accelerates uniformly along a straight road at 4 m/s². What distance (in metres) does it travel in the first 5 seconds?",
        "options": [],
        "correct_answer": "50",
        "numerical_tolerance": 0.01,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "Using s = ut + ½at² with u = 0, a = 4 m/s², and t = 5 s: s = 0 + ½ × 4 × 5² = 2 × 25 = 50 m.",
    },
    {
        "subject": "Physics",
        "chapter": "Motion in a Plane",
        "type": "single_mcq",
        "difficulty": "Medium",
        "statement": "A projectile is launched from level ground with speed 20 m/s at an angle of 45° above the horizontal. Taking g = 10 m/s², what is its horizontal range?",
        "options": [
            ("A", "20 m", False),
            ("B", "30 m", False),
            ("C", "40 m", True),
            ("D", "80 m", False),
        ],
        "correct_answer": "C",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "Horizontal range R = (u² sin 2θ) / g. Here sin(2 × 45°) = sin 90° = 1. So R = 20² / 10 = 400 / 10 = 40 m.",
    },
    {
        "subject": "Physics",
        "chapter": "Laws of Motion",
        "type": "numerical",
        "difficulty": "Medium",
        "statement": "Two blocks of masses 5 kg and 3 kg rest on a frictionless horizontal table and are connected by a light inextensible string. A horizontal force of 16 N pulls the 5 kg block away from the 3 kg block. Find the tension (in newtons) in the connecting string.",
        "options": [],
        "correct_answer": "6",
        "numerical_tolerance": 0.01,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "Both blocks accelerate together: a = F / (m₁ + m₂) = 16 / (5 + 3) = 2 m/s². Only tension pulls the 3 kg block forward, so T = 3 × 2 = 6 N.",
    },
    {
        "subject": "Physics",
        "chapter": "Work, Energy and Power",
        "type": "single_mcq",
        "difficulty": "Easy",
        "statement": "What is the kinetic energy of a 2 kg object moving with a constant speed of 6 m/s?",
        "options": [
            ("A", "12 J", False),
            ("B", "18 J", False),
            ("C", "36 J", True),
            ("D", "72 J", False),
        ],
        "correct_answer": "C",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "Kinetic energy K = ½mv² = ½ × 2 × 6² = 36 J.",
    },
    {
        "subject": "Physics",
        "chapter": "System of Particles",
        "type": "single_mcq",
        "difficulty": "Medium",
        "statement": "Two particles of masses 2 kg and 6 kg are placed on the x-axis at x = 0 m and x = 8 m respectively. Where is their centre of mass located?",
        "options": [
            ("A", "x = 2 m", False),
            ("B", "x = 4 m", False),
            ("C", "x = 5 m", False),
            ("D", "x = 6 m", True),
        ],
        "correct_answer": "D",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "x_cm = (m₁x₁ + m₂x₂) / (m₁ + m₂) = (2×0 + 6×8) / (2 + 6) = 48 / 8 = 6 m.",
    },
    {
        "subject": "Physics",
        "chapter": "Rotational Motion",
        "type": "multi_mcq",
        "difficulty": "Hard",
        "statement": "A uniform solid sphere of mass M and radius R rolls without slipping down a rough inclined plane of inclination θ starting from rest (moment of inertia about diameter is ⅖MR²). Which of the following statements are correct?",
        "options": [
            ("A", "Its linear acceleration down the plane is (5/7) g sin θ.", True),
            ("B", "After descending vertical height h, its centre-of-mass speed is √(10gh/7).", True),
            ("C", "Its rotational kinetic energy is 5/7 of its total kinetic energy.", False),
            ("D", "Static friction acts upward along the inclined plane.", True),
        ],
        "correct_answer": "A,B,D",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "For pure rolling, a = g sin θ / (1 + I/MR²) = g sin θ / (1 + 2/5) = (5/7)g sin θ (A true). Energy conservation: Mgh = ½Mv²(1 + 2/5) = (7/10)Mv², so v = √(10gh/7) (B true). Rotational KE is (2/5)/(7/5) = 2/7 of total KE (C false). Friction provides the clockwise/rolling torque and acts up the incline (D true).",
    },
    {
        "subject": "Physics",
        "chapter": "Gravitation",
        "type": "single_mcq",
        "difficulty": "Medium",
        "statement": "If the acceleration due to gravity on Earth's surface is g, what is its value at a height h = R equal to Earth's radius?",
        "options": [
            ("A", "g / 2", False),
            ("B", "g / 4", True),
            ("C", "g / 8", False),
            ("D", "g / 9", False),
        ],
        "correct_answer": "B",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "g' = g · R² / (R + h)². Putting h = R gives g' = g · R² / (2R)² = g / 4.",
    },
    {
        "subject": "Physics",
        "chapter": "Mechanical Properties of Solids",
        "type": "numerical",
        "difficulty": "Medium",
        "statement": "A steel wire of length 2 m and cross-sectional area 1 mm² (10⁻⁶ m²) is stretched by a tensile force of 100 N. If Young's modulus of steel is 2 × 10¹¹ Pa, calculate the extension of the wire in millimetres (mm).",
        "options": [],
        "correct_answer": "1",
        "numerical_tolerance": 0.01,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "ΔL = (F L) / (A Y) = (100 × 2) / (10⁻⁶ × 2 × 10¹¹) = 200 / (2 × 10⁵) = 10⁻³ m = 1 mm.",
    },
    {
        "subject": "Physics",
        "chapter": "Mechanical Properties of Fluids",
        "type": "single_mcq",
        "difficulty": "Hard",
        "statement": "Water (density 1000 kg/m³) flows steadily through a horizontal pipe whose cross-sectional area narrows from 4 cm² to 2 cm². If the speed in the wider section is 2 m/s, what is the pressure drop (P₁ − P₂) between the wide and narrow sections?",
        "options": [
            ("A", "2 kPa", False),
            ("B", "4 kPa", False),
            ("C", "6 kPa", True),
            ("D", "8 kPa", False),
        ],
        "correct_answer": "C",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "By continuity, A₁v₁ = A₂v₂ ⇒ v₂ = (4/2) × 2 = 4 m/s. By Bernoulli's equation for horizontal flow, P₁ − P₂ = ½ρ(v₂² − v₁²) = ½ × 1000 × (16 − 4) = 6000 Pa = 6 kPa.",
    },
    {
        "subject": "Physics",
        "chapter": "Thermal Properties of Matter",
        "type": "numerical",
        "difficulty": "Easy",
        "statement": "How much heat energy (in kilojoules, kJ) is required to raise the temperature of 2 kg of water by 5 K? Take the specific heat capacity of water as 4200 J/(kg·K).",
        "options": [],
        "correct_answer": "42",
        "numerical_tolerance": 0.05,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "Q = m c ΔT = 2 × 4200 × 5 = 42,000 J = 42 kJ.",
    },
    {
        "subject": "Physics",
        "chapter": "Thermodynamics",
        "type": "multi_mcq",
        "difficulty": "Hard",
        "statement": "One mole of an ideal monatomic gas initially at temperature T expands isobarically until its volume doubles. Which of the following statements are correct?",
        "options": [
            ("A", "The final temperature of the gas is 2T.", True),
            ("B", "Work done by the gas equals RT.", True),
            ("C", "The ratio of work done to heat supplied (W/Q) is 2/5.", True),
            ("D", "The change in internal energy ΔU is equal to 2RT.", False),
        ],
        "correct_answer": "A,B,C",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "At constant pressure, V ∝ T, so doubling V doubles T to 2T (A true). W = PΔV = nRΔT = 1·R·(2T−T) = RT (B true). For monatomic gas, C_v = 3R/2 so ΔU = (3/2)RT (D false). Q = ΔU + W = (5/2)RT, so W/Q = 1 / (5/2) = 2/5 (C true).",
    },
    {
        "subject": "Physics",
        "chapter": "Kinetic Theory",
        "type": "single_mcq",
        "difficulty": "Medium",
        "statement": "If the absolute temperature of an ideal gas is increased to 4 times its initial value, its root-mean-square (rms) molecular speed becomes:",
        "options": [
            ("A", "Half of its initial value", False),
            ("B", "2 times its initial value", True),
            ("C", "4 times its initial value", False),
            ("D", "16 times its initial value", False),
        ],
        "correct_answer": "B",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "v_rms = √(3RT/M), so v_rms ∝ √T. When T becomes 4T, v_rms becomes √4 = 2 times its initial value.",
    },
    {
        "subject": "Physics",
        "chapter": "Oscillations",
        "type": "numerical",
        "difficulty": "Hard",
        "statement": "A particle executes simple harmonic motion described by x(t) = 0.1 sin(10t), where x is in metres and t is in seconds. Find the magnitude of its maximum acceleration in m/s².",
        "options": [],
        "correct_answer": "10",
        "numerical_tolerance": 0.01,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "Comparing with x = A sin(ωt), we get amplitude A = 0.1 m and angular frequency ω = 10 rad/s. Maximum acceleration a_max = ω²A = 10² × 0.1 = 100 × 0.1 = 10 m/s².",
    },
    # =========================== CHEMISTRY (14) ===========================
    {
        "subject": "Chemistry",
        "chapter": "Some Basic Concepts of Chemistry",
        "type": "numerical",
        "difficulty": "Easy",
        "statement": "How many moles of calcium carbonate (CaCO₃, molar mass = 100 g/mol) are present in a 25 g sample?",
        "options": [],
        "correct_answer": "0.25",
        "numerical_tolerance": 0.005,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "Number of moles n = given mass / molar mass = 25 / 100 = 0.25 mol.",
    },
    {
        "subject": "Chemistry",
        "chapter": "Structure of Atom",
        "type": "single_mcq",
        "difficulty": "Easy",
        "statement": "Which pair of principal (n) and azimuthal (l) quantum numbers represents a 3p orbital?",
        "options": [
            ("A", "n = 3, l = 0", False),
            ("B", "n = 3, l = 1", True),
            ("C", "n = 3, l = 2", False),
            ("D", "n = 2, l = 1", False),
        ],
        "correct_answer": "B",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "The shell number gives n = 3. The subshell notation s, p, d, f corresponds to l = 0, 1, 2, 3, so for a p-orbital l = 1.",
    },
    {
        "subject": "Chemistry",
        "chapter": "Structure of Atom",
        "type": "numerical",
        "difficulty": "Medium",
        "statement": "Calculate the energy (in electron-volts, eV) of a photon having wavelength 620 nm. Use the approximation hc = 1240 eV·nm.",
        "options": [],
        "correct_answer": "2",
        "numerical_tolerance": 0.02,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "Photon energy E = hc / λ = 1240 eV·nm / 620 nm = 2 eV.",
    },
    {
        "subject": "Chemistry",
        "chapter": "Classification of Elements",
        "type": "single_mcq",
        "difficulty": "Easy",
        "statement": "Which of the following elements has the highest first ionization enthalpy?",
        "options": [
            ("A", "Lithium (Li)", False),
            ("B", "Beryllium (Be)", False),
            ("C", "Boron (B)", False),
            ("D", "Carbon (C)", True),
        ],
        "correct_answer": "D",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "Across period 2, effective nuclear charge increases. Accounting for Be's filled 2s² subshell, the order is Li < B < Be < C. Hence Carbon has the highest first ionization enthalpy among the four.",
    },
    {
        "subject": "Chemistry",
        "chapter": "Chemical Bonding",
        "type": "multi_mcq",
        "difficulty": "Medium",
        "statement": "Which of the following species have a linear molecular geometry according to VSEPR theory?",
        "options": [
            ("A", "CO₂", True),
            ("B", "BeCl₂ (gas phase)", True),
            ("C", "H₂O", False),
            ("D", "C₂H₂ (ethyne)", True),
        ],
        "correct_answer": "A,B,D",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "CO₂, gaseous BeCl₂, and ethyne (HC≡CH) all have sp-hybridised central atoms with no lone pairs on the central atom, giving linear geometry (180°). H₂O has two lone pairs on oxygen and is bent (~104.5°).",
    },
    {
        "subject": "Chemistry",
        "chapter": "Chemical Bonding",
        "type": "single_mcq",
        "difficulty": "Hard",
        "statement": "According to Molecular Orbital Theory (MOT), what is the bond order of the N₂⁺ ion?",
        "options": [
            ("A", "2.0", False),
            ("B", "2.5", True),
            ("C", "3.0", False),
            ("D", "3.5", False),
        ],
        "correct_answer": "B",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "N₂ has 14 electrons and bond order 3 (N_b = 10, N_a = 4). Forming N₂⁺ removes one electron from the bonding σ2p_z orbital, leaving N_b = 9, N_a = 4. Bond order = (9 − 4) / 2 = 2.5.",
    },
    {
        "subject": "Chemistry",
        "chapter": "Chemical Thermodynamics",
        "type": "numerical",
        "difficulty": "Medium",
        "statement": "For a chemical reaction at 300 K, ΔH = −90 kJ/mol and ΔS = −200 J/(mol·K). Calculate the Gibbs free energy change ΔG in kJ/mol.",
        "options": [],
        "correct_answer": "-30",
        "numerical_tolerance": 0.1,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "Convert ΔS to kJ/(mol·K): ΔS = −0.2 kJ/(mol·K). Then ΔG = ΔH − TΔS = −90 − (300 × −0.2) = −90 + 60 = −30 kJ/mol.",
    },
    {
        "subject": "Chemistry",
        "chapter": "Equilibrium",
        "type": "single_mcq",
        "difficulty": "Medium",
        "statement": "What is the pH of a 0.001 M aqueous solution of HCl (a strong monoprotic acid) at 298 K?",
        "options": [
            ("A", "1", False),
            ("B", "2", False),
            ("C", "3", True),
            ("D", "4", False),
        ],
        "correct_answer": "C",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "HCl dissociates completely, so [H⁺] = 0.001 M = 10⁻³ M. Therefore, pH = −log₁₀[H⁺] = −log₁₀(10⁻³) = 3.",
    },
    {
        "subject": "Chemistry",
        "chapter": "Equilibrium",
        "type": "numerical",
        "difficulty": "Hard",
        "statement": "For the gas-phase equilibrium A(g) ⇌ 2B(g), the equilibrium concentrations are measured as [A] = 0.5 mol/L and [B] = 1.0 mol/L. What is the numerical value of the equilibrium constant K_c?",
        "options": [],
        "correct_answer": "2",
        "numerical_tolerance": 0.01,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "By definition, K_c = [B]² / [A] = (1.0)² / 0.5 = 1.0 / 0.5 = 2.",
    },
    {
        "subject": "Chemistry",
        "chapter": "Redox Reactions",
        "type": "single_mcq",
        "difficulty": "Easy",
        "statement": "What is the oxidation state of manganese (Mn) in potassium permanganate (KMnO₄)?",
        "options": [
            ("A", "+5", False),
            ("B", "+6", False),
            ("C", "+7", True),
            ("D", "+4", False),
        ],
        "correct_answer": "C",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "Since K is +1 and each O is −2 in a neutral molecule: (+1) + x + 4(−2) = 0 ⇒ x − 7 = 0 ⇒ x = +7.",
    },
    {
        "subject": "Chemistry",
        "chapter": "Organic Chemistry: Basic Principles",
        "type": "single_mcq",
        "difficulty": "Medium",
        "statement": "What is the correct IUPAC name of the hydrocarbon CH₃−CH(CH₃)−CH₂−CH₃?",
        "options": [
            ("A", "2-methylbutane", True),
            ("B", "3-methylbutane", False),
            ("C", "Pentane", False),
            ("D", "2-ethylpropane", False),
        ],
        "correct_answer": "A",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "The longest continuous carbon chain contains 4 carbons (butane). Numbering from the end closest to the methyl substituent gives it locant 2, so the IUPAC name is 2-methylbutane.",
    },
    {
        "subject": "Chemistry",
        "chapter": "Organic Chemistry: Basic Principles",
        "type": "multi_mcq",
        "difficulty": "Hard",
        "statement": "Which of the following statements about electronic effects and reaction intermediates in organic chemistry are correct?",
        "options": [
            ("A", "The tert-butyl carbocation (CH₃)₃C⁺ is more stable than the isopropyl carbocation (CH₃)₂CH⁺.", True),
            ("B", "The nitro group (−NO₂) exhibits a strong −I (electron-withdrawing inductive) effect.", True),
            ("C", "Inductive effect operates permanently through sigma (σ) bonds.", True),
            ("D", "A methyl carbocation (CH₃⁺) is more stable than a tertiary carbocation.", False),
        ],
        "correct_answer": "A,B,C",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "Greater hyperconjugation (9 α-H vs 6 α-H) and +I donation make (CH₃)₃C⁺ more stable than (CH₃)₂CH⁺ (A true, D false). −NO₂ strongly withdraws electrons via −I and −M effects (B true). Inductive polarisation acts through σ bonds and decreases rapidly with distance (C true).",
    },
    {
        "subject": "Chemistry",
        "chapter": "Hydrocarbons",
        "type": "single_mcq",
        "difficulty": "Easy",
        "statement": "What is the general molecular formula of acyclic alkenes containing exactly one carbon-carbon double bond?",
        "options": [
            ("A", "CₙH₂ₙ₊₂", False),
            ("B", "CₙH₂ₙ", True),
            ("C", "CₙH₂ₙ₋₂", False),
            ("D", "CₙHₙ", False),
        ],
        "correct_answer": "B",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "Introducing one double bond reduces the hydrogen count by 2 relative to alkanes (CₙH₂ₙ₊₂), giving CₙH₂ₙ (for n ≥ 2).",
    },
    {
        "subject": "Chemistry",
        "chapter": "Hydrocarbons",
        "type": "single_mcq",
        "difficulty": "Medium",
        "statement": "What is the major product formed when HBr adds to propene (CH₃−CH=CH₂) in the absence of peroxides?",
        "options": [
            ("A", "1-bromopropane", False),
            ("B", "2-bromopropane", True),
            ("C", "1,2-dibromopropane", False),
            ("D", "Propane", False),
        ],
        "correct_answer": "B",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "Without peroxides, electrophilic addition follows Markovnikov's rule via the more stable secondary carbocation CH₃−CH⁺−CH₃. Br⁻ attacks C2, yielding 2-bromopropane as the major product.",
    },
    # =========================== MATHEMATICS (14) ===========================
    {
        "subject": "Mathematics",
        "chapter": "Sets",
        "type": "numerical",
        "difficulty": "Easy",
        "statement": "If two finite sets A and B satisfy n(A) = 20, n(B) = 15, and n(A ∩ B) = 7, find n(A ∪ B).",
        "options": [],
        "correct_answer": "28",
        "numerical_tolerance": 0.01,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "By inclusion-exclusion, n(A ∪ B) = n(A) + n(B) − n(A ∩ B) = 20 + 15 − 7 = 28.",
    },
    {
        "subject": "Mathematics",
        "chapter": "Relations and Functions",
        "type": "single_mcq",
        "difficulty": "Easy",
        "statement": "What is the domain of the real-valued function f(x) = √(x − 3)?",
        "options": [
            ("A", "(−∞, 3]", False),
            ("B", "(3, ∞)", False),
            ("C", "[3, ∞)", True),
            ("D", "ℝ (all real numbers)", False),
        ],
        "correct_answer": "C",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "For √(x − 3) to be defined in ℝ, the expression inside the square root must be non-negative: x − 3 ≥ 0 ⇒ x ≥ 3, i.e., [3, ∞).",
    },
    {
        "subject": "Mathematics",
        "chapter": "Trigonometric Functions",
        "type": "single_mcq",
        "difficulty": "Medium",
        "statement": "What is the exact value of sin(75°)?",
        "options": [
            ("A", "(√6 − √2) / 4", False),
            ("B", "(√6 + √2) / 4", True),
            ("C", "(√3 + 1) / 2", False),
            ("D", "(√3 − 1) / 4", False),
        ],
        "correct_answer": "B",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "sin(75°) = sin(45° + 30°) = sin 45° cos 30° + cos 45° sin 30° = (1/√2)(√3/2) + (1/√2)(1/2) = (√3 + 1)/(2√2) = (√6 + √2)/4.",
    },
    {
        "subject": "Mathematics",
        "chapter": "Complex Numbers",
        "type": "numerical",
        "difficulty": "Medium",
        "statement": "Find the modulus |z| of the complex number z = 3 + 4i.",
        "options": [],
        "correct_answer": "5",
        "numerical_tolerance": 0.01,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "For z = a + bi, |z| = √(a² + b²). Thus |3 + 4i| = √(3² + 4²) = √(9 + 16) = √25 = 5.",
    },
    {
        "subject": "Mathematics",
        "chapter": "Linear Inequalities",
        "type": "single_mcq",
        "difficulty": "Easy",
        "statement": "Which interval represents the real solution set of the inequality 3x − 5 < 7?",
        "options": [
            ("A", "(−∞, 4)", True),
            ("B", "(−∞, 4]", False),
            ("C", "(4, ∞)", False),
            ("D", "(−∞, 2/3)", False),
        ],
        "correct_answer": "A",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "Adding 5 to both sides gives 3x < 12. Dividing by 3 gives x < 4, which corresponds to the open interval (−∞, 4).",
    },
    {
        "subject": "Mathematics",
        "chapter": "Permutations and Combinations",
        "type": "numerical",
        "difficulty": "Medium",
        "statement": "How many 3-digit numbers with all digits distinct can be formed using the digits {1, 2, 3, 4, 5}?",
        "options": [],
        "correct_answer": "60",
        "numerical_tolerance": 0.01,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "Number of permutations = ⁵P₃ = 5 × 4 × 3 = 60 distinct 3-digit numbers.",
    },
    {
        "subject": "Mathematics",
        "chapter": "Binomial Theorem",
        "type": "single_mcq",
        "difficulty": "Medium",
        "statement": "What is the middle term in the binomial expansion of (x + 1/x)⁶ (where x ≠ 0)?",
        "options": [
            ("A", "10", False),
            ("B", "15", False),
            ("C", "20", True),
            ("D", "20x²", False),
        ],
        "correct_answer": "C",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "The expansion has 6 + 1 = 7 terms, so the 4th term (r = 3) is the middle term: T₄ = ⁶C₃ · x⁶⁻³ · (1/x)³ = 20 · x³ · x⁻³ = 20.",
    },
    {
        "subject": "Mathematics",
        "chapter": "Sequences and Series",
        "type": "numerical",
        "difficulty": "Medium",
        "statement": "Find the sum of the first 10 terms of the arithmetic progression 3, 7, 11, 15, …",
        "options": [],
        "correct_answer": "210",
        "numerical_tolerance": 0.01,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "Here a = 3, d = 4, n = 10. Using Sₙ = (n/2)[2a + (n − 1)d]: S₁₀ = 5[6 + 9 × 4] = 5 × 42 = 210.",
    },
    {
        "subject": "Mathematics",
        "chapter": "Straight Lines",
        "type": "single_mcq",
        "difficulty": "Hard",
        "statement": "What is the perpendicular distance of the point (3, −4) from the straight line 3x + 4y + 5 = 0?",
        "options": [
            ("A", "2 / 5", True),
            ("B", "12 / 5", False),
            ("C", "2", False),
            ("D", "5 / 2", False),
        ],
        "correct_answer": "A",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "Perpendicular distance d = |Ax₁ + By₁ + C| / √(A² + B²) = |3(3) + 4(−4) + 5| / √(9 + 16) = |9 − 16 + 5| / 5 = |−2| / 5 = 2/5.",
    },
    {
        "subject": "Mathematics",
        "chapter": "Conic Sections",
        "type": "multi_mcq",
        "difficulty": "Hard",
        "statement": "Consider the ellipse x²/25 + y²/9 = 1. Which of the following statements are true?",
        "options": [
            ("A", "Its eccentricity is e = 4/5.", True),
            ("B", "Its foci lie at (±4, 0).", True),
            ("C", "The length of its latus rectum is 18/5.", True),
            ("D", "The length of its major axis is 5.", False),
        ],
        "correct_answer": "A,B,C",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "Here a = 5, b = 3, and c = √(a² − b²) = √(25 − 9) = 4. So e = c/a = 4/5 (A true), foci are (±c, 0) = (±4, 0) (B true), latus rectum = 2b²/a = 18/5 (C true). Major axis length is 2a = 10, not 5 (D false).",
    },
    {
        "subject": "Mathematics",
        "chapter": "Introduction to Three-Dimensional Geometry",
        "type": "numerical",
        "difficulty": "Easy",
        "statement": "Calculate the distance between the points P(1, 2, 3) and Q(4, 6, 3) in 3D space.",
        "options": [],
        "correct_answer": "5",
        "numerical_tolerance": 0.01,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "Distance PQ = √[(4 − 1)² + (6 − 2)² + (3 − 3)²] = √[9 + 16 + 0] = √25 = 5.",
    },
    {
        "subject": "Mathematics",
        "chapter": "Limits and Derivatives",
        "type": "single_mcq",
        "difficulty": "Medium",
        "statement": "Evaluate lim (x → 0) [sin(5x) / x].",
        "options": [
            ("A", "0", False),
            ("B", "1", False),
            ("C", "1 / 5", False),
            ("D", "5", True),
        ],
        "correct_answer": "D",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "Rewrite as 5 · [sin(5x) / (5x)]. Using lim (u → 0) (sin u / u) = 1 with u = 5x, the limit equals 5 × 1 = 5.",
    },
    {
        "subject": "Mathematics",
        "chapter": "Statistics",
        "type": "numerical",
        "difficulty": "Hard",
        "statement": "Find the population variance (σ²) of the data set {2, 4, 6, 8, 10}.",
        "options": [],
        "correct_answer": "8",
        "numerical_tolerance": 0.01,
        "marks": 4,
        "negative_marks": 0,
        "explanation": "Mean x̄ = (2 + 4 + 6 + 8 + 10) / 5 = 6. Squared deviations: 16, 4, 0, 4, 16. Variance σ² = (16 + 4 + 0 + 4 + 16) / 5 = 40 / 5 = 8.",
    },
    {
        "subject": "Mathematics",
        "chapter": "Probability",
        "type": "multi_mcq",
        "difficulty": "Hard",
        "statement": "Two fair six-sided dice are rolled simultaneously. Let E be the event that the sum is 7, and F be the event that both dice show even numbers. Which statements are correct?",
        "options": [
            ("A", "P(E) = 1/6", True),
            ("B", "P(F) = 1/4", True),
            ("C", "Events E and F are mutually exclusive.", True),
            ("D", "P(E ∪ F) = 1/3", False),
        ],
        "correct_answer": "A,B,C",
        "marks": 4,
        "negative_marks": 1,
        "explanation": "Total outcomes = 36. E has 6 outcomes {(1,6),(2,5),(3,4),(4,3),(5,2),(6,1)}, so P(E) = 6/36 = 1/6 (A true). F has 3 × 3 = 9 outcomes, so P(F) = 9/36 = 1/4 (B true). The sum of two even numbers is always even, so E ∩ F = ∅ (C true). Thus P(E ∪ F) = 1/6 + 1/4 = 5/12, not 1/3 (D false).",
    },
]


PRESET_TESTS = [
    {
        "title": "PCM Class 11 Foundation Mock #1",
        "description": "Balanced starter mock test with 3 sample questions each from Physics, Chemistry, and Mathematics covering single MCQ, multiple MCQ, and numerical formats.",
        "subject": None,
        "duration_minutes": 25,
        "question_indices": [0, 1, 2, 14, 15, 18, 28, 29, 31],
    },
    {
        "title": "Physics Mechanics & Rotation Checkpoint",
        "description": "Focused Class 11 Physics checkpoint covering kinematics, laws of motion, energy, centre of mass, rolling motion, and gravitation.",
        "subject": "Physics",
        "duration_minutes": 20,
        "question_indices": [1, 2, 3, 4, 5, 6, 7],
    },
    {
        "title": "Chemistry & Maths Speed Sprint",
        "description": "Mixed drill testing chemical bonding, thermodynamics, equilibrium, combinatorics, conics, limits, and probability.",
        "subject": None,
        "duration_minutes": 25,
        "question_indices": [18, 19, 20, 22, 33, 35, 37, 39, 41],
    },
]


def seed_database(db_path: str | None = None, verbose: bool = True) -> None:
    target = db_path or Config.DATABASE_PATH
    init_db(target)
    conn = _connect(target)
    conn.row_factory = sqlite3.Row

    try:
        # 1. Seed demo users (idempotent)
        demo_users = [
            (
                "Admin Mentor",
                "admin@jeeace.local",
                "admin",
                generate_password_hash("Admin@123"),
                "admin",
                "Mentor",
                2028,
                0,
            ),
            (
                "Arjun Sharma",
                "student@jeeace.local",
                "arjun_jee",
                generate_password_hash("Student@123"),
                "student",
                "Class 11",
                2028,
                20,
            ),
        ]
        for u in demo_users:
            conn.execute(
                """
                INSERT OR IGNORE INTO users
                (name, email, username, password_hash, role, class_level, target_year, daily_goal)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                u,
            )

        admin_row = conn.execute(
            "SELECT id FROM users WHERE role = 'admin' ORDER BY id LIMIT 1"
        ).fetchone()
        admin_id = admin_row["id"] if admin_row else None

        # 2. Seed subjects & chapters (idempotent)
        subject_map: dict[str, int] = {}
        chapter_map: dict[tuple[str, str], int] = {}

        for s in SUBJECTS_DATA:
            conn.execute(
                """
                INSERT OR IGNORE INTO subjects (name, code, slug, description, accent_color, display_order)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (s["name"], s["code"], s["slug"], s["description"], s["accent_color"], s["display_order"]),
            )
            s_row = conn.execute("SELECT id FROM subjects WHERE name = ?", (s["name"],)).fetchone()
            subject_map[s["name"]] = s_row["id"]

            for idx, ch_name in enumerate(s["chapters"], start=1):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO chapters (subject_id, name, slug, display_order, is_active)
                    VALUES (?, ?, ?, ?, 1)
                    """,
                    (s_row["id"], ch_name, slugify(ch_name), idx),
                )
                c_row = conn.execute(
                    "SELECT id FROM chapters WHERE subject_id = ? AND name = ?",
                    (s_row["id"], ch_name),
                ).fetchone()
                chapter_map[(s["name"], ch_name)] = c_row["id"]

        # 3. Seed sample questions ONLY if questions table is empty
        existing_q_count = conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
        created_question_ids: list[int] = []

        if existing_q_count == 0:
            for q in SAMPLE_QUESTIONS:
                s_id = subject_map[q["subject"]]
                c_id = chapter_map[(q["subject"], q["chapter"])]
                cur = conn.execute(
                    """
                    INSERT INTO questions
                    (subject_id, chapter_id, question_type, statement, difficulty,
                     correct_answer, numerical_tolerance, explanation, marks, negative_marks,
                     is_sample, created_by)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        s_id,
                        c_id,
                        q["type"],
                        q["statement"],
                        q["difficulty"],
                        q["correct_answer"],
                        q.get("numerical_tolerance", 0.01),
                        q["explanation"],
                        q["marks"],
                        q["negative_marks"],
                        admin_id,
                    ),
                )
                q_id = cur.lastrowid
                created_question_ids.append(q_id)

                for opt_idx, (label, text, is_correct) in enumerate(q["options"], start=1):
                    conn.execute(
                        """
                        INSERT INTO question_options (question_id, option_label, option_text, is_correct, display_order)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (q_id, label, text, 1 if is_correct else 0, opt_idx),
                    )
        else:
            rows = conn.execute("SELECT id FROM questions WHERE is_sample = 1 ORDER BY id").fetchall()
            created_question_ids = [r["id"] for r in rows]

        # 4. Seed preset mock tests ONLY if mock_tests table is empty
        existing_t_count = conn.execute("SELECT COUNT(*) FROM mock_tests").fetchone()[0]
        if existing_t_count == 0 and len(created_question_ids) >= len(SAMPLE_QUESTIONS):
            for test in PRESET_TESTS:
                s_id = subject_map[test["subject"]] if test["subject"] else None
                q_ids = [created_question_ids[i] for i in test["question_indices"]]
                total_marks = 0.0
                for q_id in q_ids:
                    m = conn.execute("SELECT marks FROM questions WHERE id = ?", (q_id,)).fetchone()
                    if m:
                        total_marks += float(m["marks"])

                cur = conn.execute(
                    """
                    INSERT INTO mock_tests
                    (title, description, test_type, subject_id, duration_minutes,
                     total_marks, question_count, is_published, created_by)
                    VALUES (?, ?, 'preset', ?, ?, ?, ?, 1, ?)
                    """,
                    (
                        test["title"],
                        test["description"],
                        s_id,
                        test["duration_minutes"],
                        total_marks,
                        len(q_ids),
                        admin_id,
                    ),
                )
                test_id = cur.lastrowid
                for order_idx, q_id in enumerate(q_ids, start=1):
                    conn.execute(
                        """
                        INSERT INTO test_questions (test_id, question_id, question_order)
                        VALUES (?, ?, ?)
                        """,
                        (test_id, q_id, order_idx),
                    )

        conn.commit()
        if verbose:
            q_total = conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
            c_total = conn.execute("SELECT COUNT(*) FROM chapters").fetchone()[0]
            t_total = conn.execute("SELECT COUNT(*) FROM mock_tests").fetchone()[0]
            print(f"Seeded JEE Ace database: {c_total} chapters, {q_total} sample questions, {t_total} preset mock tests.")
    finally:
        conn.close()


if __name__ == "__main__":
    seed_database(verbose=True)
