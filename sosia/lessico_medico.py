"""Lessico clinico (solo elenchi, senza dipendenze): lo usano dati.py e medicina.py (vedi medicina.py)."""

SPECIALITA = """Medicina Chirurgia Cardiologia Cardiochirurgia Emodinamica Elettrofisiologia Ortopedia Traumatologia Pediatria
Neonatologia Ginecologia Ostetricia Neurologia Neurochirurgia Neuroradiologia Neuropsichiatria Psichiatria Psicologia
Psicoterapia Geriatria Lungodegenza Reumatologia Ematologia Oncologia Radioterapia Radiologia Radiodiagnostica
Endoscopia Digestiva Gastroenterologia Epatologia Proctologia Pneumologia Broncopneumologia Fisiopatologia Respiratoria
Nefrologia Dialisi Urologia Andrologia Endocrinologia Diabetologia Dietologia Dietetica Nutrizione Clinica Allergologia
Immunologia Infettivologia Infettive Tropicali Dermatologia Venereologia Oculistica Oftalmologia Otorinolaringoiatria
Otorino Audiologia Foniatria Odontoiatria Stomatologia Maxillo Maxillofacciale Anestesia Rianimazione Intensiva
Subintensiva Semintensiva Terapia Fisiatria Riabilitazione Riabilitativa Neuromotoria Cardiologica Cardiorespiratoria
Senologia Angiologia Flebologia Vascolare Toracica Plastica Ricostruttiva Bariatrica Senologica Algologia Antalgica
Palliative Palliativa Hospice Nucleare Patologia Anatomia Patologica Istologia Citologia Citopatologia Microbiologia
Virologia Biochimica Trasfusionale Immunoematologia Ematochimica Ematochimici Laboratorio Analisi Poliambulatorio
Ambulatorio Ambulatoriale Ambulatori Degenza Reparto Accettazione Emergenza Urgenza Stroke Unit UTIC UTIN TIN Day
Hospital Surgery Service Ostetrico Ginecologico Ostetrica Logopedia Ortottica Podologia Fisioterapia Fisioterapista
Igiene Epidemiologia Prevenzione Consultorio Medicina Legale Sanitaria Sanitario Distrettuale Ospedaliera Ospedaliero
Ortopedica Pediatrica Neonatale Neurologica Oncologica Ematologica Psichiatrica Geriatrica Internistica Interna
Generale Specialistica Diagnostica Interventistica Toracopolmonare Epatobiliare Pancreatica Colorettale Senologia""".split()
LABORATORIO = """Emoglobina Ematocrito Globuli Leucociti Eritrociti Piastrine Neutrofili Linfociti Monociti
Eosinofili Basofili Reticolociti Glicemia Glicata Azotemia Creatinina Creatininemia Clearance Sodio Potassio Cloro Calcio
Magnesio Fosforo Fosfatasi Alcalina Bilirubina Totale Diretta Indiretta Albumina Proteine Protidogramma Elettroforesi
Uricemia Colesterolo Trigliceridi Troponina Procalcitonina Lattati Ammoniemia Lipasi Amilasi Fibrinogeno Folati
Omocisteina Sideremia Ferritina Transferrina Vitamina Cobalamina Emogasanalisi Emogas Urinocoltura Emocoltura
Coprocoltura Tampone Tamponi Sierologia Quantiferon Calprotectina Transaminasi Gamma Antigene Anticorpi Anticorpo
Immunoglobuline Complemento Coagulazione Emocromo Emocromocitometrico Formula Leucocitaria Sedimento Urine Feci Esame
Esami Prelievo Risultato Risultati Valori Riferimento Richiedente Refertato Validato Validazione Provenienza Campione
Materiale Siero Plasma Sangue Intero Capillare Venoso Arterioso Urinario Microalbuminuria Proteinuria Glicosuria
Ematuria Peso Specifico Corpi Chetonici Nitriti Paratormone Calcitonina Tireoglobulina Cortisolo Aldosterone Renina
Prolattina Testosterone Estradiolo Progesterone Insulinemia Peptide Lipoproteina Apolipoproteina Aptoglobina Mioglobina
Antitrombina Proteina Reattiva Ves Eritrosedimentazione Glucosio Bicarbonati Osmolalità Elettroliti Ionogramma
Ecografia Ecocardiogramma Ecocolordoppler Elettrocardiogramma Elettroencefalogramma Elettromiografia Spirometria
Scintigrafia Mammografia Radiografia Tomografia Risonanza Angiografia Coronarografia Colonscopia Gastroscopia
Broncoscopia Cistoscopia Biopsia Agoaspirato Citologico Istologico Densitometria Moc Holter Doppler Encefalo Torace
Addome Rachide Cranio Bacino Pelvi Colonna Cervicale Dorsale Lombare Lombosacrale Arti Superiori Inferiori Ginocchio
Anca Spalla Gomito Polso Caviglia Piede Mano Femore Omero Tibia Perone Radio Ulna Bacino Cervello Midollo Cuore
Polmoni Polmone Fegato Reni Rene Milza Pancreas Tiroide Prostata Vescica Utero Ovaie Mammella Colon Retto Stomaco
Esofago Duodeno Ileo Digiuno Carotidi Aorta Coronarie Contrasto Mdc Proiezioni Proiezione Ecg Eeg Emg Rx Tc Tac Rmn
Rm Pet Spect Dexa Cpk Ldh Got Gpt Ast Alt Ggt Alp Pcr Inr Ptt Aptt Hb Hct Mcv Mch Mchc Rdw Wbc Rbc Plt Tsh Psa Cea
Bnp Hba1c Fe""".split()
FARMACI = """Insulina Eparina Cortisone Paracetamolo Ibuprofene Ketoprofene Diclofenac Nimesulide Naprossene Ketorolac
Amoxicillina Clavulanico Ceftriaxone Cefazolina Cefixima Piperacillina Tazobactam Levofloxacina Ciprofloxacina
Azitromicina Claritromicina Vancomicina Teicoplanina Meropenem Imipenem Linezolid Daptomicina Gentamicina Amikacina
Metronidazolo Fluconazolo Voriconazolo Aciclovir Valaciclovir Oseltamivir Cotrimossazolo Trimetoprim Sulfametossazolo
Rifampicina Isoniazide Furosemide Torasemide Spironolattone Canrenoato Canrenone Idroclorotiazide Clortalidone Indapamide
Ramipril Enalapril Lisinopril Perindopril Zofenopril Captopril Losartan Valsartan Olmesartan Irbesartan Candesartan
Telmisartan Sacubitril Amlodipina Nifedipina Lercanidipina Felodipina Diltiazem Verapamil Bisoprololo Metoprololo
Atenololo Carvedilolo Nebivololo Propranololo Sotalolo Digossina Amiodarone Dronedarone Flecainide Propafenone Ivabradina
Ranolazina Nitroglicerina Isosorbide Doxazosina Clonidina Warfarin Acenocumarolo Rivaroxaban Apixaban Edoxaban
Dabigatran Enoxaparina Fondaparinux Nadroparina Clopidogrel Ticagrelor Prasugrel Acetilsalicilico Atorvastatina
Rosuvastatina Simvastatina Pravastatina Ezetimibe Fenofibrato Metformina Gliclazide Glimepiride Repaglinide Pioglitazone
Sitagliptin Vildagliptin Linagliptin Empagliflozin Dapagliflozin Canagliflozin Liraglutide Dulaglutide Semaglutide
Glargine Lispro Aspart Degludec Detemir Glulisina Levotiroxina Metimazolo Allopurinolo Febuxostat Colchicina Prednisone
Prednisolone Metilprednisolone Desametasone Betametasone Idrocortisone Deflazacort Pantoprazolo Omeprazolo Lansoprazolo
Esomeprazolo Rabeprazolo Ranitidina Famotidina Domperidone Metoclopramide Ondansetron Lattulosio Macrogol Rifaximina
Mesalazina Sulfasalazina Budesonide Azatioprina Mercaptopurina Metotrexato Methotrexate Idrossiclorochina Leflunomide
Ciclosporina Tacrolimus Micofenolato Adalimumab Infliximab Etanercept Certolizumab Golimumab Ustekinumab Vedolizumab
Secukinumab Rituximab Tocilizumab Abatacept Denosumab Teriparatide Alendronato Risedronato Zoledronico Levodopa Carbidopa
Benserazide Pramipexolo Ropinirolo Rotigotina Rasagilina Selegilina Safinamide Entacapone Opicapone Amantadina Donepezil
Rivastigmina Galantamina Memantina Quetiapina Olanzapina Risperidone Aripiprazolo Aloperidolo Clozapina Paliperidone
Promazina Clotiapina Litio Valproato Sertralina Paroxetina Citalopram Escitalopram Fluoxetina Fluvoxamina Venlafaxina
Duloxetina Mirtazapina Trazodone Vortioxetina Bupropione Amitriptilina Clomipramina Lorazepam Alprazolam Diazepam
Delorazepam Clonazepam Bromazepam Lormetazepam Triazolam Zolpidem Levetiracetam Carbamazepina Oxcarbazepina Lamotrigina
Fenitoina Fenobarbital Lacosamide Topiramato Pregabalin Gabapentin Tramadolo Ossicodone Tapentadolo Fentanil
Buprenorfina Morfina Codeina Naloxone Metadone Salbutamolo Formoterolo Salmeterolo Vilanterolo Indacaterolo Tiotropio
Glicopirronio Umeclidinio Beclometasone Fluticasone Mometasone Montelukast Teofillina Colecalciferolo Calcifediolo
Calcitriolo Cianocobalamina Folico Acido Ferroso Solfato Tamsulosina Alfuzosina Silodosina Finasteride Dutasteride
Sildenafil Tadalafil Ossigeno Albumina Emazie Concentrate Plasma Fisiologica Glucosata Soluzione Ringer Lattato
Bicarbonato Cloruro Kcl Mannitolo Destrosio Elettrolitica Parenterale Enterale Antibiotico Antibiotici Antibiotica
Anticoagulante Antiaggregante Diuretico Analgesico Antidolorifico Antipiretico Antiemetico Antipsicotico Antidepressivo
Ansiolitico Antiepilettico Broncodilatatore Gastroprotettore Antistaminico Corticosteroide Cortisonico Insulinica
Coumadin Sintrom Lasix Cardioaspirin Cardirene Aspirinetta Eutirox Tirosint Xarelto Eliquis Pradaxa Lixiana Clexane
Seleparina Fraxiparina Inhixa Arixtra Pantorc Pantopan Lansox Nexium Losec Antra Peptazol Lantus Toujeo Abasaglar
Novorapid Humalog Apidra Levemir Tresiba Trulicity Ozempic Victoza Januvia Galvus Trajenta Jardiance Forxiga
Glucophage Metforal Triatec Congescor Concor Cardicor Seloken Lopresor Dilatrend Nebilox Tenormin Norvasc Zanedip
Olmetec Plaunac Lobivon Cozaar Diovan Micardis Entresto Torvast Crestor Zocor Ezetrol Inegy Aldactone Kanrenol
Luvion Lanoxin Cordarone Multaq Almarytm Rytmonorm Procoralan Ranexa Nitroderm Sinemet Madopar Stalevo Mirapexin
Requip Neupro Azilect Xadago Ongentys Mantadan Aricept Ebixa Exelon Reminyl Seroquel Haldol Serenase Risperdal
Abilify Zyprexa Leponex Xeplion Entumin Talofen Entact Cipralex Elopram Seropram Zoloft Tatig Daparox Sereupin
Prozac Efexor Cymbalta Xeristar Remeron Trittico Brintellix Wellbutrin Laroxyl Anafranil Xanax Frontal Tavor
Lexotan Valium Rivotril Minias Halcion Stilnox Depakin Depakine Tegretol Tolep Keppra Lamictal Gardenale Vimpat
Topamax Lyrica Neurontin Contramal Oxycontin Targin Depalgos Durogesic Palexia Tachipirina Efferalgan Perfalgan
Brufen Moment Oki Voltaren Toradol Aulin Bentelan Deltacortene Medrol Urbason Ventolin Broncovaleas Seretide Spiriva
Foster Symbicort Relvar Trimbow Trelegy Anoro Ultibro Onbrez Singulair Plavix Brilique Efient Humira Remicade
Enbrel Stelara Entyvio Cosentyx MabThera Asacol Pentasa Salofalk Entocort Imuran Purinethol Plaquenil Arava Tapazole
Zyloric Adenuric Ferrograd Ferro Folina Dibase Didrogyl Rocaltrol Fosamax Prolia Forsteo Omnic Avodart Proscar Cialis
Viagra Augmentin Zimox Rocefin Tazocin Levoxacin Tavanic Ciproxin Zitromax Klacid Bactrim Diflucan Zovirax Flagyl
Targosid Meronem Merrem Zyvoxid Normix Laevolac Movicol Plasil Peridon Motilium Zofran Buscopan Riopan Maalox Gaviscon
Calciparina Natecal Cacit Lasitone Konakion Vitamina Bisolvon Fluimucil Mucosolvan Sobrepin Lexotan Rivastigmina
Chrono Retard Forte Mite Compresse Capsule Fiale Gocce Bustine Cerotto Cerotti Sciroppo Supposte Flacone""".split()
# Eponimi che si scrivono anche senza la malattia («Parkinson», «Alzheimer», «Holter»): da soli non sono persone.
EPONIMI = """Parkinson Alzheimer Crohn Hodgkin Basedow Hashimoto Addison Cushing Raynaud Sjögren Sjogren Paget Dupuytren
Barrett Kaposi Ménière Meniere Behçet Behcet Wegener Bechterew Fallot Marfan Huntington Duchenne Asperger Tourette
Creutzfeldt Jakob Guillain Barré Barre Holter Doppler Papanicolaou Gleason Apgar Karnofsky Barthel Tinetti Braden Conley
Mallampati Lasègue Lasegue Babinski Romberg Mingazzini Wassermann Mantoux Coombs Kernig Brudzinski Lhermitte Chvostek
Trousseau Rovsing Blumberg Homans Phalen Tinel Lachman Valsalva Seldinger Foley Hartmann Whipple Billroth Nissen
Bassini Shouldice Desault Wilms Ewing Burkitt Hirschsprung Meckel Zenker Kienböck Kienbock Perthes Osgood Schlatter
Tietze Pickwick Wernicke Korsakoff Broca Willebrand Fanconi Gaucher Fabry Lyme Kawasaki Horton Reiter Budd Chiari
Ganong Zollinger Ellison Mallory Ehlers Danlos Legg Calvé Calve Friedreich Brugada Bankart Morton Colles Monteggia
Hoehn Yahr Glasgow Wolff Quervain Peyronie Bouchard Heberden Lown Swan Ganz Fontaine Leriche Kussmaul Cheyne Stokes
Biot Korotkoff Murphy Mcburney Burney Lanz Grocco Giordano Wells Geneva Garden Weber Gustilo Neer Schatzker Salter
Frankel Asia Hunt Hess Fisher Spetzler Borrmann Lauren Dukes Breslow Clark Ann Arbor Binet Rai Durie Salmon Masaoka
Bosniak Kellgren Lawrence Outerbridge Fazekas Cobb Ficat Steinberg Tönnis Tonnis Dixon Mcdonald Rankin Nihss Edss
Nyha Child Pugh Meld Ranson Apache Sofa Curb Wilson Graves Still Down Conn Patrick Thompson Hoffmann Allen Kehr Cullen
Turner Grey Rotor Gilbert Crigler Najjar Dubin Johnson Bartter Gitelman Liddle Alport Berger Goodpasture Churg Strauss
Takayasu Schönlein Schonlein Henoch Sweet Sézary Sezary Waldenström Waldenstrom Kahler Cushing Sheehan Simmonds Klinefelter
Noonan Prader Willi Angelman Rett Edwards Patau Williams Pompe Tay Sachs Niemann Pick Hurler Hunter Krabbe Canavan
Charcot Marie Tooth Arnold Dandy Walker Moyamoya Binswanger Lewy Pick Lennox Gastaut West Dravet Jackson Todd Bell
Ramsay Horner Brown Séquard Sequard Wallenberg Weber Benedikt Parinaud Adie Argyll Robertson Lambert Eaton Erb Klumpke
Volkmann Sudeck Baker Hoffa Osgood Haglund Sever Freiberg Köhler Kohler Scheuermann Bennett Rolando Smith Barton
Galeazzi Essex Lopresti Maisonneuve Jones Lisfranc Chopart Pott Tillaux Segond Bankart Hill Sachs Stener Mallet
Boutonnière Gamekeeper Kocher Lichtenstein Trendelenburg Thomas Ortolani Barlow Galeazzi Pavlik Kirschner Ilizarov
Küntscher Kuntscher Gamma Austin Moore Hemi Charnley Merkel Klatskin Pancoast Krukenberg Virchow Sister Mary Joseph
Blumer Courvoisier Murphy Boas Mallory Weiss Plummer Vinson Zenker Killian Schatzki Barrett Menetrier Ménétrier
Peutz Jeghers Lynch Gardner Turcot Cowden Kasabach Merritt Sturge Weber Hippel Lindau Bourneville Recklinghausen
Fahr Wilson Menkes Refsum Krabbe Alexander Canavan Zellweger Leigh Kearns Sayre Leber Stargardt Coats Eales Behçet
Hansen Levine White Pugh Morgagni Eustachio Achille Pap Falloppio Malpighi Santorini Wirsung Vater Oddi Glisson Douglas
Corti Golgi Purkinje Schwann Ranvier Langerhans Kupffer Bowman Henle Sertoli Leydig Graaf Willis Monro Luschka Magendie
Sylvius Broca Brodmann Heschl Meynert Betz Hering Breuer Starling Frank Bainbridge Bezold Jarisch Cushing
Korotkov Mingazzini Barré Grasset Gaenslen Wasserman Lasègue Bragard Laségue Spurling Adson Yergason
Speed Neer Hawkins Jobe Apley Mcmurray McMurray Steinmann Thessaly Finkelstein Froment Wartenberg Durkan Hoover Schober
Faber Fabere Ober Thomas Ely Ortolani Trendelenburg Duchenne Gowers Hallpike Dix Epley Semont Unterberger Fukuda
Weber Rinne Schwabach Bing Gellé Valsalva Toynbee Frenzel Halmagyi Romberg Holmes Stewart Hoffmann Rossolimo Chaddock
Oppenheim Gordon Schaefer Lhermitte Kernig Brudzinski Lasègue Wassermann Mantoux Tine Heaf Widal Weil Felix Paul
Bunnell Coombs Donath Landsteiner Kleihauer Betke Schilling Ziehl Neelsen Gram Giemsa Wright Papanicolaou
Grocott Perls Masson Holter Doppler Swan Ganz Seldinger Groshong Hickman Port Picc Foley Nelaton Tiemann Pezzer
Malecot Sengstaken Blakemore Miller Abbott Cantor Kehr Penrose Redon Jackson Pratt
Blake Hemovac Bülau Bulau Pleur Heimlich Guedel Mayo Magill Macintosh Miller Fastrach Ambu Venturi Boussignac
Hudson Bird Bennett Glasgow Ramsay Richmond Riker Aldrete Mallampati Cormack Lehane Apfel Caprini Khorana""".split()
_ESCLUSE_EPONIMI = {"Down", "Still", "Conn", "Patrick", "Thompson", "Wilson", "Allen", "Johnson", "Turner", "Grey", "Brown",
                    "Smith", "Jones", "Thomas", "Hill", "Mary", "Joseph", "Arnold", "Marie", "Jackson", "Todd", "Bell",
                    "West", "Edwards", "Williams", "Hunter", "Walker", "Clark", "Ann", "Arbor", "Asia", "Hunt", "Gamma",
                    "Austin", "Moore", "Hemi", "Sister", "Alexander", "Child", "Garden", "Lawrence", "Dixon", "Lynch",
                    "Gardner", "Sweet", "Fisher", "Salmon", "Barton", "Bennett", "Hess", "Robertson", "Lambert", "Eaton",
                    "Wells", "Geneva", "Giordano", "Galeazzi", "Monteggia", "Valsalva", "Mingazzini", "Grocco", "Bassini",
                    "Rai", "Lewy", "Pick", "Leigh", "Coats", "Essex", "Jones", "Mallet", "Hunter", "Sever", "Haglund",
                    "Hoffa", "Erb", "Adie", "Fahr", "Lauren", "Dukes", "Neer", "Salter", "Frankel", "Spetzler", "Murphy",
                    # cognomi italiani diffusi: «tuba di Eustachio» resta vera solo dopo la malattia (medicina.py)
                    "Santorini", "Morgagni", "Malpighi", "Falloppio", "Corti", "Golgi", "Rolando", "Eustachio",
                    "Achille", "Lopresti", "Oddi", "Ortolani", "Venturi", "Chiari", "Colonna", "Ferro", "Forte",
                    "Caviglia", "Masson", "Wirsung"}
# parole che da sole possono essere un nome o una parola inglese: valgono solo nella zona dopo la malattia
LESSICO_MEDICO = SPECIALITA + LABORATORIO + FARMACI + [x for x in EPONIMI if x not in _ESCLUSE_EPONIMI]
