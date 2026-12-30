# Could a reference library help the chat CAD tools? Feasibility report

Written 22 December 2026. Research only: web pages were read; nothing was downloaded, installed or signed up for, no paid request was made, and no project code changed. This is not legal advice.

**How to read the source notes.** Every link was checked on 22 December 2026 by research assistants reading the live page. "Verified" means the actual terms or dataset page was read. "Partial" means only official excerpts (search snippets, cached or archived copies) were seen. **NOT VERIFIED** means the page could not be read (several maker sites block automated reading) or the fact came from memory or a third party. Estimates are marked **EST**.

---

## 1. Summary (for the founder)

**Short answer: yes, a small, hand-picked reference library is feasible on your PC and is legally manageable. A big downloaded dataset is not worth it now. It would not fix our main failures and carries licence risk.**

What the evidence says:

1. **The things that cost us most are not things a dataset knows.** Our benchmark losses come from *intent* questions about a specific sketch: is this part hollow or solid, which axis carries the "89", is the bottom closed. Public datasets cannot answer that for your drawing. The 18 Dec run showed the danger: a reasonable general rule ("real bottles are hollow, 2 mm wall") dropped the bottle score from 0.536 to 0.144, because the benchmark bottle is a solid outer body. A library of "typical" answers can make this worse unless every suggestion is shown as a guess and confirmed.
2. **Where a library can help:**
   - typical proportions when no size is given (an earbud head is about 20 mm, a mouse about 120 x 65 x 40 mm);
   - a checklist of what is usually inside each kind of part (bores in a bearing block, open underside on a cast housing), turned into **questions** rather than answers;
   - worked example scripts in **our** CAD language for the hard shapes (lofted heads, revolved bottles, shells), so the chat does not keep relearning loft and STEP pitfalls;
   - a much larger, fairer benchmark.
3. **There is almost no public data for our hard shapes.**
   - Nearly every CAD dataset (DeepCAD, Fusion 360 Gallery, Text2CAD, CAD-Recode and their offshoots) is flat-sketch-plus-extrude mechanical parts: plates, brackets, blocks.
   - Bottles, earbuds, mice and hair dryers are essentially absent as CAD.
   - The only public set that pairs real designer product sketches with 3D models is **OpenSketch** (CC0), which we already have: 12 objects, including mouse, hair dryer and shampoo bottle.
   - One new, permissive dataset stands out. **Zero-to-CAD** (Autodesk, April 2026, Apache-2.0) has about 1 million CadQuery scripts covering loft, sweep, shell, revolve and spline, each with STEP, STL and 8 pictures. It is machine-generated, not designer-made.
4. **Licences rule out much of the field for a future commercial product.**
   - Non-commercial only: Fusion 360 Gallery, Text2CAD, CAD-Recode, ShapeNet, PartNet and CO3D.
   - Explicitly ban AI use: McMaster-Carr and CADENAS PARTcommunity.
   - Clearly usable: OpenSketch (CC0), Zero-to-CAD (Apache-2.0), Amazon Berkeley Objects metadata (CC BY 4.0), Google Scanned Objects (CC BY 4.0), the CC0/CC-BY part of Objaverse, Smithsonian CC0, NASA, Wikimedia Commons (CC0/BY/BY-SA), Onshape public documents under their default licence, and patent drawings from the official USPTO/EPO channels.
   - Measured facts (sizes, ratios) are not copyrightable. Storing cited numbers is the safest form of reference.
5. **Research elsewhere supports examples, but measures syntax more than shape.**
   - Systems that retrieve examples into the prompt (Seek-CAD, CADDesigner, STEP-LLM) report large gains in *valid code*: STEP-LLM renderability rose from 0.13 to 0.95.
   - Gains in *shape accuracy* are modest: CADDesigner IoU went from 0.265 to 0.304.
   - One study found few-shot examples made one model worse.
   - No study tests retrieval on organic products, perspective sketches or hidden insides. Claude already writes CadQuery well, so our gain must be measured on our own benchmark, not assumed.
6. **Your PC is enough.**
   - Stages 1-3 below need no GPU, no download larger than a few hundred MB, and under 1 GB of disk.
   - The full option (a 28 GB slice of Zero-to-CAD plus a search index) fits on a normal disk. Preparing it takes roughly one overnight run on the CPU (EST). No GPU is needed for search; a GPU would only matter for training our own model, which this report does not recommend.

**Recommendation.** Build a **small curated library first**: "category cards" with cited typical sizes, usual inside features and the questions to ask, plus 20-40 worked example scripts in our language, all clearly licensed. Expose it as one read-only MCP tool whose output is labelled "typical, not your part". Then A/B-test it on the existing 10-sketch benchmark before anything bigger. In parallel, consider growing the benchmark with sketches generated from Apache-licensed Zero-to-CAD parts that the library never contains.

**Decisions for you** are listed in section 9.

---

## 2. What we are trying to fix

From PROGRESS.md (chat benchmark 16 Dec, founder-answered chats 18 and 22 Dec, OpenSketch runs 10 Dec):

| Failure mode | Evidence | Can outside references help? |
|---|---|---|
| **Hidden insides**: hollow vs solid, bores, open or closed bottom | Pump housing volume 1.42-1.53x; gearbox 1.31-1.62x; bottle "hollow 2 mm wall" answer gave IoU 0.144; OpenSketch shampoo-bottle reference was a thin shell and the "solid" answer was wrong | **Partly.** A library can say what parts of a kind *usually* have inside and prompt the right question. It cannot say what *this* drawing intends. As an automatic default it can hurt, as the bottle showed. |
| **Which way a written size runs** | Bottle: "89" built along Y (0.491 as built, 0.774 turned 90°); earbud similar (0.414 vs 0.639) | **Little.** Typical proportions can flag "a spray bottle is usually wider than deep, so 89 is probably the width". That is a sanity check, not a fix. The real fix is a tool-side check or a question. |
| **Organic / head shapes** (earbud, bottle, mouse, hair dryer) | Earbud 0.41-0.68 across all methods; mouse front view 0.76-0.82 (section shape too round); STEP pole failure on revolved heads | **Yes, mainly through worked example scripts** that show how to build these shapes robustly in our language (loft spacing, avoiding pole points, flat-topped sections), plus typical size ranges. |
| **Perspective sketches without view boxes** | 09 and 10 weakest; fitted camera rarely within 15° of truth | **Little directly.** It helps indirectly through a bigger benchmark of perspective sketches with known answers to tune the camera fit. |
| **Picking proportions for unknown sizes** | Estimate rule since 9 Dec; mouse widths read wrongly by a human; no data on typical sizes | **Yes.** This is where cited dimension facts help most and cost least. |
| **Outline score steering away from the real part** | 07 and 05: chat's chosen revision was not its best | **Indirectly.** A bigger benchmark would show how often this happens and help tune the revision-choice rule. |

**Bottom line.** A library's best targets are proportions, robust modelling patterns for organic shapes, better questions about insides, and a bigger benchmark. It is not a cure for intent ambiguity.

---

## 3. Candidate sources

Grouped by kind. "Commercial?" refers to use inside a product that may one day be sold.

### 3.1 CAD datasets (editable or B-rep geometry)

| Source | What it holds | Size / formats | Licence (exact) | Commercial? | Access, maintenance | Fit for us |
|---|---|---|---|---|---|---|
| **ABC dataset** (Koch et al., CVPR 2019) | About 1M Onshape public models | Parasolid, STEP, STL, OBJ, feature files, renders, original FeatureScript; total multi-TB (**NOT VERIFIED**) | No dataset licence. "The copyright of the CAD models is owned by their creators", per Onshape ToU 1.g.ii (Verified) | Per model. Onshape's default open licence covers Free-plan public docs from 7 Aug 2018; ABC was collected about 2018, so many models may predate it (**NOT VERIFIED** per model) | Direct 10k-model chunks; static since 2019. https://deep-geometry.github.io/abc-dataset/ | Large and mixed, includes real hollows and bores, but unlabelled and too big. Low priority. |
| **Fusion 360 Gallery** (Autodesk) | Reconstruction: 8,625 designer sketch-and-extrude sequences. Segmentation: 35,680 parts. Assembly: 8,251 assemblies. Joints: 32,148 | Reconstruction 2.0 GB (JSON sequence, STEP, SMT, OBJ, PNG); Segmentation 3.1 GB; Joints 2.8 GB | "Fusion 360 Gallery Dataset License" (11/2021): "non-commercial research purposes" only; no redistribution (Verified, GitHub LICENSE.md) | **No** | GitHub; no new releases. https://github.com/AutodeskAILab/Fusion360GalleryDataset | Best record of how real designers order features, but prismatic only and non-commercial. Internal research only. |
| **DeepCAD** (ICCV 2021) | 178,238 sketch-and-extrude command sequences from ABC | JSON + h5; size **NOT VERIFIED** | Code MIT; data licence not stated, so the Onshape creator caveat is inherited | Unclear | Direct download; static. https://github.com/ChrisWu1997/DeepCAD | Base of most later datasets. Prismatic: no revolve, loft or fillet. |
| **Text2CAD** (NeurIPS 2024) | DeepCAD models with text at 4 skill levels, renders | 605 GB total; sequences 579 MB; text CSV 1.3 GB | **CC BY-NC-SA 4.0**, gated on Hugging Face (Verified) | **No** | https://huggingface.co/datasets/SadilKhan/Text2CAD | Shows how people describe parts in words. Non-commercial. |
| **CAD-Recode** (ICCV 2025) | About 1M procedurally generated CadQuery scripts | 354-378 MB | **CC BY-NC 4.0** (Verified) | **No** | https://huggingface.co/datasets/filapro/cad-recode | Idiomatic CadQuery, but prismatic and non-commercial. |
| **Zero-to-CAD** (Autodesk, arXiv 2604.24479, Apr 2026) | LLM-agent-written, execution-checked CadQuery scripts over 65 categories. Covers splines, revolve, **loft, sweep, shell**, fillet, chamfer, patterns, threads | 100k subset: 100,516 rows, **28.3 GB**. Full: 999,633 rows, 349 GB. Each row: CadQuery source, operation list, STEP, STL, 8 views (256 px) | **Apache-2.0** (Verified on both Hugging Face cards) | **Yes**, with attribution and licence notice | Hugging Face, not gated. https://huggingface.co/datasets/ADSKAILab/Zero-To-CAD-100k | **Most relevant CAD set.** Same language family as ours, covers hollow and smooth operations. Synthetic, so shapes may be odd and not designer intent. Product-category coverage **NOT VERIFIED**. |
| **CADEvolve** (arXiv 2602.16317, 2026) | About 8k parametric CadQuery generators plus programs in ABC-, CADEvolve- and ShapeNet-derived subsets, with embeddings | About 2.0M rows, 4.73 GB | Apache-2.0 (Verified on card) | Mostly; the **ShapeNet-derived subset may inherit ShapeNet's research-only terms** (**NOT VERIFIED**) | https://huggingface.co/datasets/kulibinai/cadevolve | Parametric generators are a nice idea. Avoid the ShapeNet part. |
| **Omni-CAD / CAD-MLLM** (2024) | About 450k items: text, multi-view images, points, command sequences | About 1.25 GB JSON | Card says MIT; upstream Onshape caveat remains | Unclear | https://huggingface.co/datasets/jingwei-xu-00/Omni-CAD | Prismatic image-code pairs. |
| **GenCAD-Code / CAD-Coder** (2025) | About 163k image to CadQuery pairs (DeepCAD) | About 921 MB parquet | Not stated on card | Unclear | https://huggingface.co/datasets/CADCODER/GenCAD-Code | Prismatic. |
| **CAD-Coder** (Guan et al. 2025) | About 250k text to CadQuery chat samples (from Text2CAD) | 666 MB | Card says Apache-2.0, but derived from CC BY-NC-SA Text2CAD | Doubtful | https://huggingface.co/datasets/gudo7208/CAD-Coder | Licence chain conflict; avoid. |
| **Text-to-CadQuery** (2025) | About 170k text to CadQuery pairs; includes a deterministic DeepCAD to CadQuery converter | 292 MB | None stated; upstream CC BY-NC-SA | **No** | https://huggingface.co/ricemonster/NeurIPS11092 | The converter idea is reusable; the data is not. |
| **CADPrompt / CADCodeVerify** (ICLR 2025) | 200 DeepCAD objects with **expert-written** CAD code, STL, prompts | Small | Not stated | Unclear | https://github.com/Kamel773/CAD_Code_Generation | Good template for a small human-quality benchmark. |
| **CADParser** (IJCAI 2023) | About 40k models with revolve/fillet/chamfer sequences | — | No release found | — | https://www.ijcai.org/proceedings/2023/200 | Treat as unavailable. |
| **SketchGraphs** (2020) | 15M Onshape 2D sketches as constraint graphs | About 43 GB raw; 15 GB sequences | Code MIT; data "original creators... hold the copyright" | Per model | https://github.com/PrincetonLIPS/SketchGraphs | 2D only. Low priority. |
| **MCB Mechanical Components Benchmark** (ECCV 2020) | 58,696 meshes in 68 classes (gears, nuts, brackets), from TraceParts, 3D Warehouse and GrabCAD | **NOT VERIFIED** | Repo MIT; data inherits source-site terms (restrictive) | **No** | https://github.com/stnoah1/mcb | Meshes of standard parts. Avoid. |
| **SldprtNet** (arXiv 2603.13098, 2026) | 242,606 industrial parts as STEP and **.sldprt**, scripts, 7-view images, text | **NOT VERIFIED** | Paper CC BY-NC-SA; data licence **NOT VERIFIED** | Unknown | Release link not found | Only SolidWorks-native set; watch list. |
| **Img2CAD** (You, Uy, Guibas 2024) | Furniture (chairs, tables, storage) as CAD programs | **NOT VERIFIED** | Code MIT; data licence not stated | Unclear | https://github.com/qq456cvb/Img2CAD | Furniture only. |
| **CADTalk** (CVPR 2024) | 5,288 + 45 CAD programs with per-block part names | **NOT VERIFIED** | **NOT VERIFIED** | Unknown | https://enigma-li.github.io/CADTalk | Idea of labelling code blocks by part name is useful. |

### 3.2 Sketch and drawing to CAD pairs (closest to our task)

| Source | What it holds | Licence | Fit |
|---|---|---|---|
| **OpenSketch** (SIGGRAPH Asia 2019) | Over 400 real designer concept sketches of 12 products, with 3D reference meshes, cameras and stroke labels. Products: bumps, flange, hairdryer, house, mixer, mouse, potato chip, shampoo bottle, tubes, vacuum cleaner, waffle iron, wobble surface (per PROGRESS.md, 10 Dec) | **CC0** (recorded at our 10 Dec download; official page unreachable on 22 Dec) | **Already local.** Best real benchmark for our product categories. 12 shapes only; meshes not CAD; scale unknown. |
| **CAD2Sketch** (Hähnlein et al. 2022) | A method that turns CAD sequences into concept-style perspective sketches (about 6,000 pairs) | Code and data release **NOT VERIFIED** (https://ns.inria.fr/d3/cad2sketch/ unreachable) | **Method most relevant to us**: it could generate perspective "hand-style" sketches from our own or Apache-licensed CAD. |
| **Sketch2CAD** (2020) / **Free2CAD** (2022) | Synthetic line drawings paired with sketch-and-extrude sequences | Sketch2CAD "research use"; Free2CAD code MIT, data hosting reported broken | Prismatic, synthetic. |
| **Drawing2CAD / CAD-VGDrawing** (ACM MM 2025) | 157,591 SVG engineering drawings (front, top, right, isometric) paired with DeepCAD sequences | Code MIT; data licence not stated | Clean CAD-made drawings; prismatic; internal use at most. https://github.com/lllssc/Drawing2CAD |
| **Hand2CAD / OrthoLatentCAD** (arXiv 2611.28646, Nov 2026) | 215k synthetic three-view drawings plus **1,000 real hand-drawn three-view sets** | Not released yet | Watch list: real hand drawings with ground truth. |
| **TriView2CAD / CReFT-CAD** (arXiv 2506.00568) | 200k synthetic plus 3,000 real dimensioned orthographic drawings | **NOT VERIFIED** | Watch list. |
| **CADExpert / CME-CAD** (arXiv 2512.23333) | 17,299 dimensioned drawings with CadQuery code and expert reasoning | "Open-source"; link and licence **NOT VERIFIED** | Watch list; same language as ours. |
| **BlueCAD-30K** (arXiv 2611.02433) | Six-view drawings for 29,925 Zero-to-CAD models | **NOT VERIFIED** | Shows that drawings can be generated from Apache Zero-to-CAD, which we could do ourselves. |
| **Ortho2CAD** (arXiv 2607.08891) | A pipeline that renders first-angle drawings with hidden dashed lines from STEP (over 1M drawings) | Code licence **NOT VERIFIED** | Its drawing generator is a pattern for growing our benchmark. |
| **CADSketchNet** | 58,696 computer-made sketches plus 801 hand sketches of mechanical parts | **CC BY-NC-SA 4.0** | Non-commercial; retrieval only. |
| **DifferSketching** (SIGGRAPH Asia 2022) | 3,620 freehand sketches of 136 objects by novices and experts, with models | "non-commercial research purposes only" | Non-commercial. |
| **ProSketch-3DChair, AmateurSketch-3D, VR-sketch sets** | Chairs and lamps from ShapeNet | **NOT VERIFIED**; ShapeNet terms likely | Furniture; avoid. |
| **Automotive sketch-3D set** (Springer 2026) | 635 sketch-3D pairs, 15 vehicle categories | **NOT VERIFIED** | Not our categories. |

**Finding: no public dataset pairs rough hand sketches of consumer products with editable CAD.** Searches for "ProductSketch", "DesignSketch", "SketchMesh" and "SketchCAD" found no such datasets.

### 3.3 General 3D object datasets (meshes, not CAD)

| Source | What it holds | Licence | Commercial? | Fit |
|---|---|---|---|---|
| **ShapeNet** (Core about 51k models / 55 categories; Sem with rough real sizes) | Bottles, mugs, possibly earphones (**NOT VERIFIED**); no mouse or hair dryer category | Custom terms: "only for non-commercial research and educational purposes"; gated | **No** | Avoid for product use. |
| **ModelNet 10/40** | About 12k low-quality meshes, 40 classes (bottle, cup, lamp) | Research only (third-party mirror; official page unreachable) | **No** | Avoid. |
| **PartNet / PartNet-Mobility (SAPIEN)** | Part hierarchies; articulated objects (bottle, kettle, mouse, **NOT VERIFIED**) | ShapeNet terms plus non-commercial gate | **No** | Avoid. |
| **Objaverse 1.0** | 798,759 GLB models from Sketchfab, 8.9 TB | Dataset ODC-By v1.0; per object: CC-BY 721k, CC-BY-NC-SA 52k, CC-BY-NC 25k, CC-BY-SA 16k, CC0 3.5k (Verified) | **Yes for the CC0/CC-BY subset**, with per-creator attribution | Arbitrary scale, surface-only artist meshes, no insides. Useful only for outline and silhouette references of organic products, fetched one at a time. https://huggingface.co/datasets/allenai/objaverse |
| **Objaverse-XL** | About 10M objects (GitHub, Thingiverse, Sketchfab, Polycam, Smithsonian); 1.37 GB index | Dataset ODC-By; per object varies (42 licence values incl. null, GPL); Polycam academic only | Messy | Avoid except explicitly CC0/CC-BY entries. |
| **Thingi10K** | 10,000 Thingiverse print models (2009-2015) | Per-thing open licences, filterable; code Apache-2.0 | Per item | Good for stress-testing our STL checks, not proportions. https://github.com/Thingi10K/Thingi10K |
| **ABO, Amazon Berkeley Objects** | 147,702 product listings with **real item dimensions and weight** (83 MB metadata); 7,953 artist 3D models (154 GB) | **CC BY 4.0** on the current site (the 2021 paper said CC BY-NC; the site is newer and authoritative) | **Yes** | **Best bulk source of real product dimensions.** Category coverage for mice and bottles, and model scale, **NOT VERIFIED**. https://amazon-berkeley-objects.s3.amazonaws.com/index.html |
| **Google Scanned Objects** | 1,030 scanned household items, watertight, 13 GB | "licensed under the CC-BY 4.0 License" (Verified) | **Yes** | Real organic outer shapes; true scale **NOT VERIFIED** (blog says models were downscaled). |
| **OmniObject3D** | 6,000 scans, 190 categories | **NOT VERIFIED** | Unknown | Requires account. |
| **CO3D, MVImgNet** | Videos and point clouds of everyday objects (hair dryer, mouse, bottle, **NOT VERIFIED**) | CC BY-NC 4.0 / terms of use | **No** | No real scale. Avoid. |
| **3D-FUTURE, Toys4K** | Furniture; toys | Terms of use / not stated | Unclear | Not our categories. |

### 3.4 2D sketch collections (no 3D)

| Source | Licence | Fit |
|---|---|---|
| **QuickDraw** (Google): 50M doodles, 345 categories, including wine bottle, headphones, mouse, toaster, drill, mug | **CC BY 4.0** (Verified) | Doodles, not design sketches. Only useful to recognise a category. |
| **TU-Berlin**: 20k sketches, 250 categories | CC BY 4.0 (**NOT VERIFIED** directly) | Same. |
| **Sketchy** (75k sketches), **ImageNet-Sketch** | Not stated / none | Avoid. |

### 3.5 Websites and catalogues

Licences here are per file. The platform itself usually grants nothing.

| Source | Key terms (22 Dec 2026) | Class |
|---|---|---|
| **Thingiverse** | Terms page blocked (**NOT VERIFIED**); bought by MyMiniFactory on 12 Feb 2026, with press reporting "tighter AI controls". API terms (Partial): delete content after 30 days of non-use; display only inside your app; no redistribution | Manual, per-file CC0/CC-BY only: **needs care**. API-built library: **avoid**. |
| **Printables** (Prusa) | Terms effective 15 Oct 2026 (Verified): "The Operator does not grant any licence"; the uploader's licence governs and is irrevocable; no AI or scraping clause; no public API | **Safe** per file if CC0/CC-BY; NC/ND files need care. |
| **MakerWorld** (Bambu) | Terms blocked; own "Standard Digital File License" bars redistribution (from forums); sued other sites over bulk re-uploads, Nov 2025 | **Avoid.** |
| **Cults3D, MyMiniFactory** | Mostly "Private Use"/paid licences; MyMiniFactory strongly anti-AI | **Avoid.** |
| **GrabCAD** | Help page (Verified): private use; commercial use needs designer's consent; no reply means you "cannot use it for commercial purposes" | **Avoid** for a product corpus. |
| **Onshape public documents** | Terms (Verified): default "worldwide, royalty-free and non-exclusive license" to use, copy, modify, distribute for Free-plan public docs from 7 Aug 2018 without a LICENSE tab; **scrapers and data mining prohibited**; automated access only via the API agreement (**NOT VERIFIED**) | **Safe** for documents picked by hand (check each one's LICENSE tab); never scrape. |
| **McMaster-Carr** | Terms (Verified): may not "retain copies of" CAD models; bans "training or fine-tuning AI Technology"; no scraping; no competing database | **Avoid entirely.** |
| **CADENAS PARTcommunity / 3Dfindit** | Excerpts (Partial): AI use "expressly prohibited"; contractual penalties reported (EUR 20,000 per infringement plus EUR 500 per file) | **Avoid entirely.** |
| **TraceParts** | Terms (Verified): commercial use "only authorized with the express written consent" | **Avoid.** |
| **3D ContentCentral, Misumi** | Not readable (**NOT VERIFIED**); supplier models are vendor IP | **Avoid** until read. |
| **Sketchfab** | Terms effective 27 Oct 2026 (Verified): downloads under CC or Sketchfab licence; creators can tag **NoAI**, after which content may not be used for AI datasets or inputs; no bulk collection for redistribution; download API with authentication. Now owned by KitBash (announced Aug 2026) | **Safe** for CC0/CC-BY items without NoAI, via the API, with attribution. Many are scans of branded products (design-right risk). |
| **Smithsonian 3D** | CC0 items free for any use; "usage conditions apply" items are non-commercial (Partial) | **Safe** (CC0 only); few relevant objects. |
| **NASA** | Media "generally are not subject to copyright in the United States", except logos and third-party items (Verified) | **Safe**; not our categories. |
| **Wikimedia Commons** | Accepts only free licences (CC0, BY, BY-SA); "it is the responsibility of reusers" to comply; design and trademark rights may still apply (Verified) | **Safe** with attribution (BY-SA: share-alike if redistributed). Product photos and technical drawings. |
| **Openverse** | A search index; licences must be verified at source; API rate limits (Partial) | **Needs care**; good for finding, not as proof of licence. |
| **Internet Archive** | Item-by-item rights; bulk copying needs permission (Partial) | **Needs care**; no bulk use. |

### 3.6 Patents and registered designs

| Source | Terms | Class and value |
|---|---|---|
| **USPTO** | Patent text and drawings "are typically not subject to copyright restrictions", except where the applicant added a copyright notice (37 CFR 1.71; exact text **NOT VERIFIED**); website not for bulk downloads, use bulk-data products (Verified) | **Safe** (skip drawings with a copyright notice). **Design patents are drawn in orthographic multi-view style**, a good source of product-form views and of benchmark sketches. A patent publication licenses nothing; active designs must not be copied. |
| **EPO / Espacenet** | Espacenet for humans, "10 search-related actions per minute"; automated use only via Open Patent Services (free to 4 GB/week; OPS terms **NOT VERIFIED**) | **Safe** via OPS; never scrape Espacenet. |
| **Google Patents** | Google terms ask automated access to respect robots rules that disallow "crawling, training" | Manual lookups only; fetch drawings from USPTO/EPO. |
| **EUIPO DesignView, WIPO Hague / Global Design Database** | Over 111M design images; WIPO's own content CC BY 4.0, but third-party material is the user's responsibility; service terms **NOT VERIFIED** | **Needs care.** Excellent multi-view product images. Use for **study and "is this too close?" checks**, never as templates. |

### 3.7 Product dimension facts (typical sizes)

Measured facts are not copyrightable. Store numbers with a citation; never copy guide text, tables or figures wholesale.

| Topic | Facts found | Source and status |
|---|---|---|
| Computer mice | NIOSH notebook-mouse study tested mice 75-105 mm long, 35-65 mm wide; reference desktop mouse about 121 x 64 x 38 mm (the table is partly garbled, re-check). A patent cites about 122 x 69 mm as typical | https://stacks.cdc.gov/view/cdc/201413 (US government work, generally public domain). RTINGS publishes measured shapes (numbers only; their text is copyrighted) |
| Earbuds / ear | Ear-canal opening about 8.9-12.5 mm high and 5.7-9.1 mm wide (pooled about 8.5 x 6 mm), elliptical; concha depth 9-16.8 mm across studies | https://hearinghealthmatters.org/waynesworld/2017/human-concha-measurements ; https://pubmed.ncbi.nlm.nih.gov/25959317/ ; https://pmc.ncbi.nlm.nih.gov/articles/PMC12198549/ |
| Bottle necks | PCO 1881 is the 28 mm lightweight neck agreed by ISBT (2006); exact thread dimensions **NOT VERIFIED** (in supplier and standard drawings). GPI/SPI finishes (28-400, 24-410) not checked | https://www.petainer.com/28mm-pco-1881/ |
| PET bottle wall | No authoritative typical range found; one patent gives a minimum of about 0.25 mm. "0.2-0.3 mm" is **NOT VERIFIED** | — |
| Injection-moulded plastic walls | Protolabs: ABS about 1.1-3.6 mm; general guidance uniform 1-4 mm | https://protolabs.com/services/injection-molding/plastic-injection-molding/design-guidelines (numbers with citation only) |
| Real product sizes in bulk | ABO listings carry `item_dimensions` and `item_weight` | CC BY 4.0, 83 MB |

---

## 4. Legal and terms-of-service picture

### 4.1 Classification

"Guide the AI" means showing the item or facts derived from it to Claude during a chat. "Show to users" means displaying it in our app. **SAFE** assumes a licence record (source, author, licence, date, NoAI flag) is kept for every item.

| Source | Store locally | Guide AI at runtime | Show to users | Redistribute |
|---|---|---|---|---|
| OpenSketch (CC0) | SAFE | SAFE | SAFE | SAFE |
| Zero-to-CAD (Apache-2.0) | SAFE | SAFE | SAFE (attribution) | SAFE (keep licence notice) |
| ABO metadata, Google Scanned Objects (CC BY 4.0) | SAFE | SAFE | SAFE (attribution) | SAFE (attribution) |
| Objaverse CC0/CC-BY items; Sketchfab CC0/CC-BY not NoAI | SAFE | SAFE | SAFE (per-creator attribution) | SAFE per licence |
| Printables CC0/CC-BY items | SAFE | SAFE | SAFE (attribution) | SAFE per licence |
| Wikimedia Commons (CC0/BY/BY-SA) | SAFE | SAFE | SAFE (attribution) | SAFE (BY-SA: same licence) |
| Smithsonian CC0, NASA | SAFE | SAFE | SAFE (no logos or endorsement) | SAFE |
| Onshape public docs (default licence, picked by hand) | SAFE | SAFE | SAFE | SAFE (check LICENSE tab; no scraping) |
| USPTO drawings (bulk channel) | SAFE | SAFE | SAFE (skip copyright notices) | SAFE |
| EPO via OPS | SAFE | SAFE | SAFE | NEEDS CARE |
| Cited dimension facts (any source) | SAFE | SAFE | SAFE (cite) | SAFE (numbers, not copied text) |
| Thingiverse items (by hand) | NEEDS CARE | NEEDS CARE | NEEDS CARE | NEEDS CARE |
| EUIPO / WIPO design images | NEEDS CARE | NEEDS CARE (study and clearance only) | NEEDS CARE | AVOID |
| ABC, DeepCAD, SketchGraphs, Omni-CAD, Drawing2CAD, CADPrompt, GenCAD-Code (unclear or inherited licences) | NEEDS CARE | NEEDS CARE (internal experiments) | AVOID | AVOID |
| Fusion 360 Gallery, Text2CAD, CAD-Recode, ShapeNet, PartNet, ModelNet, CO3D, DifferSketching, CADSketchNet (non-commercial) | NEEDS CARE (research only) | AVOID in the product | AVOID | AVOID |
| GrabCAD, MakerWorld, Cults3D, MyMiniFactory, TraceParts, 3D ContentCentral, Misumi | AVOID | AVOID | AVOID | AVOID |
| McMaster-Carr, CADENAS (explicit AI bans) | AVOID | AVOID | AVOID | AVOID |

### 4.2 Background in plain language (not legal advice)

1. **A 3D file and the product it shows are protected differently.**
   - The file can be the modeller's copyright work.
   - The product's shape is protected mostly by design patents (US, 15 years), registered designs (EU, up to 25 years; unregistered 3 years) and trade dress, not by copyright.
   - **Licence-clean files do not make it safe to reproduce a branded earbud or mouse shape.** Learn typical proportions; never output or present near-copies of identifiable products. Showing branded reference models in our app increases our own exposure.
2. **Facts are free; documents are not.** Sizes, ratios and standard dimensions are facts (US: *Feist*). Standards documents and design guides are copyrighted, so store numbers with citations, not their tables.
3. **EU text-and-data mining.**
   - The DSM Directive allows mining of lawfully accessed content unless the rights holder opted out in a machine-readable way. The *Kneschke v. LAION* line of cases (Hamburg, 10 Dec 2025) left the opt-out standard unsettled.
   - Contract terms such as McMaster-Carr's or CADENAS's AI bans apply regardless.
   - The EU AI Act's copyright duties fall mainly on model trainers (Anthropic). We would be pulled in only if we trained or fine-tuned our own model.
4. **US fair use** (as reported from secondary legal sources; **NOT VERIFIED** by reading the judgments):
   - *Bartz v. Anthropic* (2025): training on lawfully acquired books was fair use, but building a library from pirated copies was not; a settlement was approved in 2026.
   - *Kadrey v. Meta* (2025): fair use on that record.
   - *Thomson Reuters v. Ross*: the Third Circuit (reported 29 Sep 2026) found training a competing tool on Westlaw headnotes was not fair use.
   - **Key point:** a retrieval library that stores copies and shows them to users is ordinary copying and display, not training. It relies on the licence, not on fair use.
5. **India** (partly unverified): the Copyright Act 1957 has no text-and-data-mining exception, only fair dealing (s.52) for research and private use. DPIIT proposed a blanket-licence model in Dec 2025 (consultation closed Feb 2026); no enacted change was found. The Designs Act 2000 protects registered designs. **Get a short legal review before any commercial launch.**

---

## 5. How a reference library could help the MCP: five options

The MCP rules in AGENTS.md matter here. The tools may read only `inbox/`, `examples/drawings/` and `outputs/opensketch/data/`, may never call an AI provider, and must never execute non-interpreted code. A reference tool would need **a new allowed read-only folder** (for example `references/`), which is a founder decision. Retrieved scripts are untrusted code and could only ever run through the restricted interpreter, like any chat script.

### (a) Retrieval of similar parts (category, silhouette, description)

- **What it is:** given the sketch (or the chat's description), return the 3-5 most similar library parts as small pictures plus their key proportions and features.
- **Benefit against our failures:**
  - Moderate for proportions and for reminding the chat of features (a hair dryer has a nozzle taper and a strap handle).
  - Low for intent: retrieval returns the *typical* part, and the founder's objective rejects "similar" parts.
  - Silhouette search on rough perspective sketches is unproven: general image embeddings were not built for line sketches. No permissive sketch-specific embedding model was found.
- **How it plugs in:** a new read-only MCP tool `find_references(text, category?, k=3)` returning text plus PNG images (MCP tool results can carry images; our tools already return images). The index would be a local file: SQLite full-text search plus vectors (sqlite-vec or FAISS) built from DINOv2 or SigLIP2 embeddings of rendered silhouettes. Both models are Apache-2.0.
- **Risk:** **high anchoring.** A near-neighbour pulls proportions toward the reference, not toward the sketch. Mitigations:
  - Show references only *after* the chat has written its own description.
  - Label every result "typical, not your part".
  - Never return whole scripts for a near-duplicate.
  - Keep benchmark parts out of the library.

### (b) Example scripts in our CAD language (few-shot patterns)

- **What it is:** 20-60 short, tested scripts in our restricted language, each showing one *technique*: revolved bottle with pole-safe ends (the 19 Dec STEP fix), multi-section loft with gentle spacing, flat-topped mouse sections, shell with an open face, bores and counterbores, angled face cut on a smooth head.
- **Benefit:** high for organic and smooth-shape build reliability. Several benchmark chats burned builds on loft bulges, surface folds and STEP pole failures (notes on synthetic-05 and test 7). It is also the best-supported use in the literature: CADDesigner, Seek-CAD and STEP-LLM all gain most in valid code. Little effect on intent errors.
- **How it plugs in:** either extend `language_reference` (e.g. `language_reference(examples="loft")`) or add a tool `example_scripts(technique)`. Sources:
  - **hand-written by us** (cleanest licence; matches our language exactly);
  - **adapted from Zero-to-CAD** (Apache-2.0, keep attribution).
  - Converting DeepCAD or Fusion 360 sequences would be easy, since they are only sketch-and-extrude, but they teach what Claude already does well, and Fusion 360 is non-commercial. Not worth it.
- **Risk:** low if examples show techniques on *generic* shapes ("a lofted pebble") rather than benchmark categories. Leakage: an example earbud script would be a reference answer for the earbud benchmark, so avoid category-specific examples for benchmark categories, or hold those categories out.

### (c) Typical-proportion priors

- **What it is:** "category cards" for about 10-20 product types (bottle, spray bottle, earbud, mouse, hair dryer, flange, bearing block, pump housing, bracket, enclosure). Each holds cited ranges: overall size, ratios (neck vs body diameter, head vs stem), typical wall thickness, usual radii.
- **Benefit:**
  - Directly addresses "picking proportions for unknown sizes".
  - Gives a sanity check for "which way does the size run": if the chat's built ratio is far outside the usual range, it should re-read the drawing or ask.
  - Cheap to build, small, and licence-safe (facts with citations).
- **How it plugs in:**
  - The same tool as (e), e.g. `category_card("mouse")`, returning text only.
  - Every value must enter the description as an `ESTIMATE:` assumption (existing project rule) and be confirmed by the user.
  - Optionally, a check in the tools that compares the built size ratios with the card's range and warns, never blocks.
- **Risk:** medium. A typical value can override what the drawing shows (the drawn proportions must win over the card), and the founder's benchmark parts may be atypical on purpose. Keep cards as ranges, not single numbers.

### (d) A larger benchmark with ground truth

- **What it is:** today we have 10 synthetic sketches plus OpenSketch's 12 objects (no scale), with one run each, so run-to-run spread is unknown. Options:
  1. **Generate hand-style sketches from Apache-licensed Zero-to-CAD parts** (filter for loft, shell and revolve rows), with orthographic and perspective views. We control the ground truth, scale and licence. This follows Ortho2CAD and BlueCAD-30K, and our own synthetic set.
  2. **OpenSketch with a chosen scale** (already local; mouse, hair dryer and bottle runs exist).
  3. **US design-patent drawings** as rough multi-view "sketches" of real products, with no ground-truth CAD: score outline fidelity only, and use expired designs only.
  4. **Watch list:** Hand2CAD's 1,000 real hand-drawn three-view sets and TriView2CAD's 3,000 real drawings, once released with licences.
- **Benefit:** high, but indirect. It measures every other change (including options a, b, c and e) with less luck, and shows how often the outline score steers wrong.
- **How it plugs in:** not an MCP tool, by design, like `score_chat_runs.py`. Benchmark parts and anything derived from them must never enter the reference library.
- **Risk:** leakage if the same Zero-to-CAD parts sit in both the library and the benchmark; split by part and by near-duplicate. Cost: each benchmark chat uses plan usage.

### (e) Hollow/solid and internal-feature priors per category

- **What it is:** a short list per category of what is *usually* inside and what to ask. For example:
  - Pump housing: closed or open floor? Inlet and outlet bores through the wall?
  - Gearbox housing: usually open underneath for assembly, with bearing bores.
  - Bottle: real bottles are hollow, but a "body" model is often solid; ask.
- **Benefit:** medium to high for **hidden insides**, our most expensive failure (1.3-1.6x volumes), **if used to ask, not to decide**. 18 Dec showed a confident default ("bottles are hollow") costing 0.39 IoU. 22 Dec showed answered questions fixing most of the outer shape.
- **How it plugs in:** part of the category card, as "usual inside features" and "questions to ask". Combine with the existing `section_view` so the chat checks its own section against the answer.
- **Risk:** medium (wrong default). Must never be applied silently, which is consistent with the AGENTS.md rule that missing information surfaces as questions.

### Summary of options

| Option | Expected benefit on our failures | Cost | Leak / copy risk | Verdict |
|---|---|---|---|---|
| (b) Example scripts | High for organic build reliability | Low | Low (generic shapes) | **Do first** |
| (c) Proportion cards | Medium for unknown sizes, sanity checks | Low | Medium (anchoring) | **Do first** |
| (e) Inside-feature questions | Medium-high for hidden insides (as questions) | Low | Medium (wrong default) | **Do first** |
| (d) Bigger benchmark | High (indirect; measures everything) | Medium | Leak if not held out | **Do alongside** |
| (a) Similar-part retrieval | Low-medium; unproven on sketches | Medium-high | High (anchoring, design copying) | **Later, only if A/B shows need** |

---

## 6. Practical feasibility on the founder's PC

PC: Windows, about 16 GB RAM, no dedicated GPU assumed, local-first. Free disk space was not checked.

### 6.1 Storage

| Item | Download | Kept after preparation (EST) |
|---|---|---|
| Category cards (text, about 15 categories) | none | under 1 MB |
| 20-60 example scripts plus their STEP/STL/PNG | none (written and built locally) | 50-200 MB |
| ABO listings metadata | 83 MB | about 10 MB (filtered dimensions) |
| OpenSketch | already local (about 950 MB archive) | 0 extra |
| Zero-to-CAD 100k subset (whole) | 28.3 GB | 28 GB, or about 1-3 GB if only a filtered slice (loft/shell/revolve rows, scripts and 1-2 pictures) is kept |
| Search index for 10k parts (768-dim vectors) | — | about 30 MB |
| Google Scanned Objects (all) | 13 GB | pick tens of items: under 1 GB |
| Objaverse | 8.9 TB total | never bulk; fetch selected CC0/CC-BY items only |
| Zero-to-CAD 1M (349 GB), Text2CAD (605 GB), ABC (multi-TB) | — | **Not feasible / not needed** |

### 6.2 Preparation steps (for the larger options)

1. **Filter:** read the Zero-to-CAD parquet in parts; keep rows whose operation list contains loft, shell, revolve or sweep.
2. **Translate:** turn each kept CadQuery script into our restricted language, or discard it. The scripts are ordinary Python, so they **must never be run as Python**; only translated scripts run, through our limited worker.
3. **Build and check** each translated script in the worker (same export checks as chats).
4. **Render** silhouettes and 2-4 views from the STL (numpy/PIL or our existing renderer).
5. **Embed** pictures with DINOv2-S/B (shape similarity) and SigLIP2 (text to image). Store in sqlite-vec or FAISS plus SQLite full-text search on names and descriptions.
6. **Record a licence row** per item: source URL, licence, author, date, NoAI flag.

### 6.3 Tools and licences

| Tool | Licence | Notes |
|---|---|---|
| CadQuery | Apache-2.0 | already used |
| OpenCascade (OCCT) | LGPL-2.1 with OCCT exception | already used |
| trimesh | MIT | mesh handling |
| DINOv2 (S/14, B/14) | Apache-2.0 (code and weights) | about 21-86M parameters; CPU-capable |
| SigLIP2 base | Apache-2.0 | text and image search |
| FAISS (faiss-cpu) | MIT | vector index |
| sqlite-vec | MIT or Apache-2.0 | fits our SQLite; pre-1.0, may change |
| Blender (optional renderer) | GPL (the program, not its renders) | headless rendering possible |
| **Avoid:** MobileCLIP weights (research-only, no commercial use); DINOv3 (custom licence with conditions) | — | — |

### 6.4 Time and compute (EST, no benchmarks run)

- Embedding 10k images on a 4-8-core laptop CPU: about 2-8 min with a small model, 10-35 min with a base model.
- Silhouettes for 10k parts x 3 views: about 5-30 min.
- **The slow part is building CAD:** 0.1-5 s per part in OCCT, so 10k parts take about 0.5-10 h. Run it overnight, one worker at a time, since there is one CAD worker per computer.
- Translating CadQuery to our language for thousands of scripts is the real effort: a converter plus manual checking, **EST 1-3 weeks** of engineering for a reliable subset.
- **GPU:** not needed for any of this. A GPU only matters for training or fine-tuning a model (e.g. like Zero-to-CAD's 2B model). That is out of scope and would change our licence duties.
- **RAM:** all steps fit in 16 GB if the parquet is read in parts.

---

## 7. Prior art: who already does this, and what it shows

### 7.1 Retrieval or examples inside CAD-code generation

| System | What it does | Measured effect of retrieval / examples | Code and licence |
|---|---|---|---|
| **Seek-CAD** (arXiv 2505.17702, 2025) | Local LLM plus retrieval over 10k description-to-code pairs; hybrid vector plus keyword search, top-3 | No corpus: no compilable code. Hybrid beat vector-only (Pass@1 0.68 vs 0.56) and text-only (0.68 vs 0.47; IoU 0.745 vs 0.646) | https://github.com/Sunny-Hack/Seek-CAD, licence **NOT VERIFIED** |
| **CADDesigner** (arXiv 2508.01031, 2025) | Agent writes CadQuery-style code from text or image, visual self-correction, RAG top-3 | Without case examples, IoU 0.304 to 0.265; without API notes, no reliable models. Absolute IoU low (best 0.389) | No code found |
| **STEP-LLM** (arXiv 2601.12641, 2026) | Text to STEP with nearest example retrieved | Renderability 0.13 to 0.95 with retrieval (more tokens seen: confounded) | https://github.com/JasonShiii/STEP-LLM, **NOT VERIFIED** |
| **CADCodeVerify** (ICLR 2025) | Model checks renders of its own CadQuery and repairs | Few-shot vs zero-shot mixed: GPT-4 compile rate 92 to 96 %, small distance gain; Gemini no compile gain, **distance worse** (0.159 to 0.171) | https://github.com/Kamel773/CAD_Code_Generation |
| **CADSmith** (arXiv 2603.26512, 2026) | Multi-agent CadQuery; retrieval over API docs; kernel measurements plus visual judge | Full system vs zero-shot: median IoU 0.81 to 0.96 (no retrieval-only ablation) | No code found |
| **Zero-to-CAD** (2026) | Agent wrote about 1M CadQuery scripts with doc lookup and "adapt rather than copy" snippets; a 2B model trained on 8 views | Fine-tuned model in-distribution 82 % success, IoU 0.747; out-of-distribution (ABC) 61 % success. No retrieval ablation | Apache-2.0 data and model |
| **CADEvolve** (2026) | Evolves parametric CadQuery generators with nearest-example retrieval | No ablation | Apache-2.0 |
| **GenCAD** (2024) | Contrastive image-to-CAD embedding | Image-to-CAD retrieval over 15x more accurate than image-to-image | Licence **NOT VERIFIED** |
| **CADIR** (2026), **CAD-RAG** (IIT Madras), **Text-to-CAD Retrieval baseline** (2026) | Retrieve whole models or sub-features | Claims gains; no numbers in abstracts | Not released / **NOT VERIFIED** |

### 7.2 Closest to our architecture (no retrieval)

- **CAD-Assistant** (arXiv 2412.13810): a model with FreeCAD tools (hand-sketch parameteriser, renderers, constraint checker, **cross-section tool**). This is the same idea as our MCP. https://github.com/dimitrismallis/CAD-Assistant (licence **NOT VERIFIED**).
- **Ortho2CAD** (2026): drawings to CadQuery with self-refinement against the input views; over 11 % relative IoU gain. Its drawing generator is reusable as a pattern for benchmarks.
- **IterCAD** (ACM MM 2026): revise-or-stop repair against target views.
- **Query2CAD** (2024): FreeCAD macros with visual self-refinement.

### 7.3 Commercial tools (no published retrieval numbers)

- **Zoo Text-to-CAD:** writes Zoo's own KCL language; enterprise grounding in customer CAD; API about $0.0083/s.
- **Autodesk "neural CAD" / Project Bernini:** trained on about 10M shapes including organic ones; shipping status in 2026 **NOT VERIFIED**.
- **SolidWorks AURA:** reported still beta in mid-2026 (**NOT VERIFIED**).
- **Backflip AI:** mesh or scan to parametric CAD.
- **Adam, Leo AI:** text to CAD (**NOT VERIFIED**).
- **Vizcom, Meshy, Tripo:** images or meshes, not B-rep.

### 7.4 What this means for us

1. Retrieval reliably helps weaker models produce *valid code in an unfamiliar format*. Our restricted language is close to CadQuery, which Claude knows, so expect a smaller gain. Our real benefit is examples of our **own pitfalls** (loft spacing, pole points, shell faces).
2. Gains in *shape accuracy* are smaller and sometimes negative. Nobody has measured retrieval on organic products, perspective sketches, hidden insides or proportion priors. **We would be the first to measure it, on our own benchmark.**
3. The most consistent wins across papers come from **render-compare loops with kernel measurements**, which we already have, and from **cross-section tools**, which we have (`section_view`).
4. Hybrid search (keywords plus vectors) beats either alone, if we ever build retrieval.
5. Zero-to-CAD's own instruction, "adapt rather than copy", acknowledges the anchoring risk.

---

## 8. Risks, unknowns and a staged plan

### 8.1 Risks

| Risk | Why it matters | Mitigation |
|---|---|---|
| **Anchoring / "similar part" results** | The founder's objective rejects similar parts; references pull proportions toward the typical one | Show references after the chat's own reading; ranges not values; label "typical, not your part"; drawing evidence always wins |
| **Wrong defaults on insides** | 18 Dec bottle: a reasonable default cost 0.39 IoU | Priors become questions, never silent choices |
| **Benchmark leakage** | Scores inflate if library and benchmark share parts or categories' worked answers | Hold out benchmark parts and near-duplicates; no category-specific example scripts for benchmark categories; test chats must not see references when measuring baseline |
| **Licence contamination** | Non-commercial or AI-banned items poison a future product | Licence row per item; allowlist only (CC0, CC-BY, CC-BY-SA, Apache, government public domain, Onshape default); purge anything unclear |
| **Design rights / branded shapes** | Reproducing a branded earbud or mouse shape | No branded models in the library; never present references as templates; legal review before launch |
| **Untrusted code** | Dataset scripts are arbitrary Python | Only translated scripts, only through the restricted interpreter and limited worker |
| **MCP rule change** | Tools may currently read only three folders | Founder decision to add a read-only `references/` folder; update AGENTS.md and MCP_SERVER.md |
| **Plan usage** | Images cost about 1,300 tokens each; chats already grow to 165k tokens | Text-first results, at most 2-3 small pictures per call |
| **Unproven benefit** | Literature gains are mostly format validity | A/B test on our benchmark before scaling |

### 8.2 Unknowns (not verified)

- Product coverage of Zero-to-CAD (are there bottle-, earbud- or mouse-like rows?) and how hard its scripts are to translate.
- Whether ABO's dimension metadata covers mice, earbuds and bottles in useful numbers.
- Real scale of Google Scanned Objects and ABO 3D models.
- Release and licence of Hand2CAD, TriView2CAD, CADExpert, SldprtNet and CAD2Sketch.
- Terms of Thingiverse (after the 2026 acquisition), MakerWorld, Cults3D, 3D ContentCentral, Misumi, EPO OPS, WIPO Hague; the full 37 CFR 1.71 text.
- How the MCP image-result path behaves on the founder's Claude Desktop build. Public bug reports mention images dropped when combined with structured content; our current tools already return images successfully.
- Whether any of this beats simply asking the founder better questions. 22 Dec results suggest answered questions are already the strongest lever.

### 8.3 Staged plan

| Stage | What | Effort (EST) | Downloads | Founder decisions / time |
|---|---|---|---|---|
| **0. Decide** | Read this report; choose licence policy and whether the MCP may read a `references/` folder | — | none | About 30-60 min |
| **1. Category cards** | 10-15 cards (our benchmark categories plus common ones): cited size ranges, ratios, wall thickness, usual inside features, **questions to ask**. Facts only, each with a citation | 1-3 days of agent work | none (web reading); optionally ABO metadata (83 MB) | Approve the categories; spot-check cards (about 1-2 h) |
| **2. Technique scripts** | 20-40 short scripts in our language on **generic** shapes: pole-safe revolve, gentle loft, flat-topped sections, shell with open face, bores/counterbores, angled cut on a smooth head. Each built in the worker; outputs stored | 3-5 days | none | Approve the list; no acceptance needed (these are references, not results) |
| **3. Tool plus A/B test** | One read-only MCP tool (`reference_card` / `example_scripts`); run the 10-sketch benchmark twice (with and without), ideally 2 runs each for spread | 1-2 days build; chats use plan usage (about 20-40 chats) | none | Approve the plan-usage spend; decide from the numbers |
| **4. Bigger benchmark** | 30-100 new sketches generated from Zero-to-CAD loft/shell/revolve parts (orthographic and perspective, hand-style), held out from any library; plus OpenSketch at a chosen scale | 1-2 weeks | Zero-to-CAD 100k (28 GB) or a streamed slice | Approve the download; approve plan usage for runs |
| **5. Retrieval index (only if stage 3 shows benefit)** | Translate a filtered Zero-to-CAD slice (1-10k parts) into our language; render; embed (DINOv2/SigLIP2); hybrid search tool returning text plus 2-3 pictures | 2-4 weeks | as stage 4 | Approve; re-check anchoring on the benchmark |
| **6. Optional** | Selected CC0/CC-BY organic outer shapes (Google Scanned Objects, Objaverse, Sketchfab without NoAI) for outline references; expired design-patent drawings as extra benchmark sketches | 1-2 weeks | tens to hundreds of items | Licence and design-rights review |

**Smallest useful first step:** stages 1 and 2 together, about 50-60 hand-made items (15 cards plus 40 scripts), all with clean licences, under 1 GB, no GPU and no paid request. This is a smaller and safer version of the suggested "50-200 hand-picked parts". Picked *parts* are less useful than picked *facts and techniques*, because whole parts are what anchors and leaks.

---

## 9. Recommendation and founder decisions

**Recommendation.**
1. Do **not** download a big dataset now.
2. Build stages 1-3: category cards with cited ranges and inside-feature *questions*, plus technique scripts in our language, served by one read-only tool, then A/B-test on the existing benchmark.
3. Grow the benchmark (stage 4) from **Apache-licensed Zero-to-CAD** parts, kept strictly apart from the library, because one run per sketch cannot yet show whether any change helps.
4. Build similar-part retrieval (stage 5) only if the A/B results justify it.
5. Throughout, the drawing and your answers win over any reference, and every reference value enters as an `ESTIMATE:` for you to confirm.

**Decisions only you can make:**
1. **Licence policy:** are we planning for commercial use? If yes, allow only CC0, CC-BY, CC-BY-SA, Apache/MIT, government public-domain works and Onshape's default licence, and exclude every non-commercial dataset, including from internal experiments, to keep things simple.
2. **New MCP folder:** may the chat tools read a new read-only `references/` folder? This changes the MCP rule in AGENTS.md.
3. **Defaults vs questions:** should category priors only ever produce *questions* (recommended), or may they set defaults that you then confirm?
4. **Plan usage** for the A/B benchmark chats (about 20-40 chats).
5. **Download approval** for stage 4: Zero-to-CAD 100k is 28 GB from Hugging Face, Apache-2.0.
6. **Branded products:** confirm that no branded consumer product models (real earbuds, mice) go into the library, even when their file licence allows it.
7. **Legal review timing:** before any commercial launch, a short review of design rights and the India/EU position.

---

## Appendix A. Process notes

- Research was done by four research assistants reading web pages on 22 December 2026. Several sites blocked automated reading or did not resolve that day: Thingiverse, MakerWorld, Cults3D, MyMiniFactory, GrabCAD terms, Misumi, CADENAS, Openverse, shapenet.org, ns.inria.fr, sapien.ucsd.edu and modelnet.cs.princeton.edu. Those rows are marked Partial or NOT VERIFIED; read them manually before relying on them.
- One assistant listed the file names in the local OpenSketch folder (`outputs/opensketch/data/`) to confirm its contents, although the brief asked not to open `outputs/`. It only listed names; no benchmark reference model was opened, and the object list above matches PROGRESS.md (10 Dec).
- Some legal developments (2026 court decisions, Sketchfab and Thingiverse ownership changes) come from news and law-firm summaries, not primary documents.

## Appendix B. Main links (all checked 22 December 2026)

- ABC: https://deep-geometry.github.io/abc-dataset/
- Fusion 360 Gallery: https://github.com/AutodeskAILab/Fusion360GalleryDataset (LICENSE.md)
- DeepCAD: https://github.com/ChrisWu1997/DeepCAD
- Text2CAD: https://huggingface.co/datasets/SadilKhan/Text2CAD
- CAD-Recode: https://huggingface.co/datasets/filapro/cad-recode · https://github.com/filaPro/cad-recode
- Zero-to-CAD: https://huggingface.co/datasets/ADSKAILab/Zero-To-CAD-100k · https://arxiv.org/abs/2604.24479
- CADEvolve: https://huggingface.co/datasets/kulibinai/cadevolve
- Omni-CAD: https://huggingface.co/datasets/jingwei-xu-00/Omni-CAD
- GenCAD-Code: https://huggingface.co/datasets/CADCODER/GenCAD-Code
- CADPrompt: https://github.com/Kamel773/CAD_Code_Generation
- SketchGraphs: https://github.com/PrincetonLIPS/SketchGraphs
- MCB: https://github.com/stnoah1/mcb
- Drawing2CAD: https://github.com/lllssc/Drawing2CAD
- CADSketchNet: https://github.com/VIEKASH2001/CADSketchNet
- OpenSketch: https://ns.inria.fr/d3/OpenSketch/ (unreachable 22 Dec) · https://research.tudelft.nl/en/publications/opensketch-a-richly-annotated-dataset-of-product-design-sketches/
- Objaverse: https://huggingface.co/datasets/allenai/objaverse · Objaverse-XL: https://github.com/allenai/objaverse-xl
- Thingi10K: https://github.com/Thingi10K/Thingi10K
- ABO: https://amazon-berkeley-objects.s3.amazonaws.com/index.html
- Google Scanned Objects: https://research.google/blog/scanned-objects-by-google-research-a-dataset-of-3d-scanned-common-household-items/
- QuickDraw: https://github.com/googlecreativelab/quickdraw-dataset
- DifferSketching: https://chufengxiao.github.io/DifferSketching
- Printables terms: https://www.prusa3d.com/page/terms-of-service-of-printablescom_231249/
- GrabCAD help: https://help.grabcad.com/article/246-how-can-models-be-used-and-shared
- Onshape terms: https://www.onshape.com/en/legal/terms-of-use
- McMaster-Carr terms: https://www.mcmaster.com/termsandconditions
- TraceParts terms: https://info.traceparts.com/general-terms-of-use
- Sketchfab terms: https://sketchfab.com/terms
- Wikimedia Commons licensing: https://commons.wikimedia.org/wiki/Commons:Licensing
- NASA media: https://www.nasa.gov/nasa-brand-center/images-and-media/
- USPTO terms: https://www.uspto.gov/terms-use-uspto-websites
- EPO fair use: https://www.epo.org/en/service-support/ordering/fair-use
- WIPO terms: https://www.wipo.int/tools/en/disclaim.html
- Seek-CAD: https://arxiv.org/html/2505.17702v3 · CADDesigner: https://arxiv.org/html/2508.01031v6 · STEP-LLM: https://arxiv.org/html/2601.12641v1 · CADCodeVerify: https://arxiv.org/html/2410.05340v2 · CADSmith: https://arxiv.org/abs/2603.26512 · CAD-Assistant: https://arxiv.org/abs/2412.13810 · Ortho2CAD: https://arxiv.org/abs/2607.08891
- DINOv2: https://github.com/facebookresearch/dinov2 · SigLIP2: https://huggingface.co/google/siglip2-base-patch16-224 · FAISS: https://github.com/facebookresearch/faiss · sqlite-vec: https://github.com/asg017/sqlite-vec · MobileCLIP: https://github.com/apple/ml-mobileclip
- MCP tool results (images allowed): https://modelcontextprotocol.io/specification/2025-11-25/server/tools
- Dimension facts: https://stacks.cdc.gov/view/cdc/201413 · https://hearinghealthmatters.org/waynesworld/2017/human-concha-measurements · https://pubmed.ncbi.nlm.nih.gov/25959317/ · https://www.petainer.com/28mm-pco-1881/ · https://protolabs.com/services/injection-molding/plastic-injection-molding/design-guidelines
- Legal summaries: https://legalblogs.wolterskluwer.com/copyright-blog/laion-round-2-machine-readable-but-still-not-actionable-the-lack-of-progress-on-tdm-opt-outs-part-1/ · https://www.polsinelli.com/publications/ai-vs-authors-update-court-approves-historic-anthropic-settlement-while-meta-litigation-continues · https://www.ballardspahr.com/insights/alerts-and-articles/2026/10/third-circuit-addresses-fair-use-in-ai-training-but-leaves-generative-ai-questions-unresolved · https://www.mondaq.com/india/copyright/1718746/exploring-the-dpiits-working-paper-on-generative-ai-and-copyright
