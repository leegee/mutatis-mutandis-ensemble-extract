## Provisional Title

**Representing Visible Difference: Extraordinary Paleness of Hair, Skin and Eyes in English Writing, c. 700-1650, with Comparative Evidence to 1914**

## Introduction

This project traces how extraordinary paleness of skin, hair and eyes is represented in surviving English writing from the Old English period to 1650, and tests whether later representations relate to this older repertoire. 

Its core is the English reception of three scriptural images of extraordinary whiteness - Lamentations 4:7, Daniel 7:9 and Revelation 1:13-14 - and whether over the period the dominant meaning attached to such bodies shifts from the sacred to the hostile and pathological. 

The project includes two scoped extensions: reusable, extensible provenance-preserving semantic web-accessible search software arising from the method, applied to a period corpus of approximately 1.75 billion words, and a limited comparative sampling of selected texts from c. 1650 to 1914 using that software.

In short, the project investigates the meanings attached to characteristics that might indicate a modern clinical diagnosis of albinism.

## Research questions

**How were representations of extraordinary pale bodies received, adapted and interpreted in English writing from c. 700 to 1650, and what continuities, transformations and discontinuities can be traced in comparative material from c. 1650 to 1914?**

1. How might the scriptural verses have been understood in their earliest textual contexts, through subsequent transmission and exegesis, and in vernacular reception?
    
2. How did English writers describe such physiognomy, and how did age, status, genre, religious context and observers’ reactions shape interpretation, including in theology, medicalisation, idealised beauty and desire?
    
3. Where do ostensibly non-sacral depictions resemble the biblical and exegetical repertoire, and where, if at all, can reception actually be demonstrated?
    
4. For a sparse, lexically unstable phenomenon, what can diachronic semantic retrieval recover that lexical searching misses, and what does it overlook or misrepresent?
   
5. As a bracketed comparative extension, how do findings from a selected sample of texts from c. 1650-1914 compare with Thomas White's 2011 social and cultural history of albinism, assessing points of convergence and divergence without attempting to replicate his medico-historical account?

My working hypothesis is that scripture and exegetical traditions established images and associations through which extraordinary bodily appearance could be understood, which may have informed subsequent English literary representation. Meanings were reinterpreted through humoral theory, natural philosophy and, increasingly, scientific and medical classification. A change in dominant construal is anticipated from the sacral, numinous or fearful towards the hostile or pathological, but not a simple inversion or a uniform progression. Earlier associations may persist alongside newer interpretations. Counter-examples, including early hostile depictions and later positive ones, will be treated as evidence against any overly linear account.

##### Significance and originality

To my knowledge, White (2011) is the only sustained historical study of the conceptualisation of 'albinism' in the English language. Extending that enquiry backwards clarifies what later discourses of race, pathology and identity may have drawn on.

Semantic search over a ~1.75 billion word corpus has only been possible in recent years, and would be well-tested by this lexically unstable phenomenon with a distinct modern conceptual term unavailable in the past. This responds to concerns about limited scholarly engagement with digital methods from Tim Hitchcock (2013) and McGillivray, Nanni and Beelen (2024).

##### Critical engagement

The central distinction I make is between individual phenotype, identified group,  and the symbolic written representation. Combinations of observation, classificatory systems, and inherited conventions may thus obscure individuals by projecting onto a generalised type. The project distinguishes the history of representations from the history of individuals.

Garland-Thomson's 'normate' (1997) frames how difference becomes conspicuous; her account of staring (2009) allows every description as an act of interpretation. Metzler (2006) helps distinguish the marvellous from the pathological. Walter (2013) shows how medieval understandings of skin and flesh complicate the relation between appearance, form and humanity; her reading of _The King of Tars_ implicates complexion in religious identity and the boundary between human and non-human. Heng and Kao shall inform my approach to medieval whiteness and its racial, religious and aesthetic associations, including beauty, desire and salvation.
 
Humoral theory linked physical appearance to constitution, environment, temperament and character: Dawson (2019) examines its role in interpreting bodily difference and social identity. 
 
Langum (2013) identifies skin as metonymic, following Ricoeur's distinction between metaphor/metonymy (resemblance/contiguity), allowing understanding of some readings of complexion as a manifestation of internal moral and spiritual qualities. Dickason (2022), through Barthes's semanticisation, shows how such meanings become naturalised. To trace persistence and change I draw on Williams' dominant, residual and emergent forms and _Keywords_, and on Koselleck's distinction between word and concept, which lets me ask when changing terminology, including the eventual 'albinism', signals changing concepts.
 
I read Christian reception through Fabiny (2009); for colour vocabulary, Biggam (2012), and Németh (2021) on facial colour in the Hebrew Bible. Hall (2004) on Anglo-Saxons' 'white ones' provides 'paradigmatic examples of dangerously seductive beauty'.
 
Together these let me ask of each representation what was seen, what was inherited, and what the description made of the figure or person described.

## Connection to Sussex

Sussex’s foundational interdisciplinary nature makes it a natural home for a project joining medieval literary studies, historical linguistics, concept-level research and digital humanities. Dr Katie Walter’s work on extraordinary bodies and skin is central to the literary-historical field; Dr Justyna Robinson’s expertise in historical semantic change, particularly conceptual development (Linguistic DNA, Fitzmaurice et al. 2017) and the Concept Analytics Lab, bears directly on the method. Dr Walter has indicated her willingness to supervise, subject to funding and formal approval, and Dr Robinson has expressed willingness to co-supervise. The Centre for Early Modern and Medieval Studies and The Keep offer a strong research environment.

## Research methods

##### Corpora

The primary English corpora are:

- Dictionary of Old English Corpus (~3 million words)
- Corpus of Middle English Prose and Verse (~12.6 million)
- Early English Books Online (~1.6 billion)
- Eighteenth Century Collections Online (~138 million; plus addition matter for comparison with White)

Approximate total: 1.755 billion words.

Supplemented by Hebrew, Aramaic, Greek and Latin scriptural and exegetical passages, and relevant Anglo-Norman material, all read in established editions and varied commentary.

The later comparison will use a bounded selection of texts from White's period.

##### Method

**1. Identifying subject texts**

The verses will be analysed philologically in their original languages, through their transmission, and in their English reception (e.g. the English _Apocalyptica_).

Secondly, an iterative semantic search is run over bespoke MacBERTh embeddings of the full assembled corpus, using an ensemble of embedding window sizes and theoretically-informed and practically tested hops. Searches begin with embeddings of exemplar words or phrases from the root corpus (eg. 'skin white as snow').
   
**2. Annotation**  

Results will be annotated against a schema that records: 

  (a) the physical characteristics described;
  (b) the language used;
  (c) their construal by narrators, observers and interpreters, including the evaluative meanings attributed to them; 
  (d) relevant interpretations in established scholarship, with references;
  (e) any original interpretation of the passage, with supporting rationale.
  
The schema will be refined iteratively: every new type of observation will be applied retrospectively to earlier records. This allows systematic comparison of construal across periods and genres and makes residual or inverted associations visible.

**3. Evaluation** 

Retrieval will be compared with conventional lexical and lemma-based searches to assess what it recovers/misses and whether it introduces systematic distortions. Preliminary work suggests the technique clusters results well by sense of use, and that this also mitigates the OCR and orthographic variation that often hampers lexical search.

**4. Circularity** 

Seeds built on my own hypothesis risk finding only what I expect. This will be mitigated against using agreed exemplars, negative-controls, and recall measured against independently identified texts.

**Model coverage and limitations**

MacBERTh is trained on text from 1450-1950. Although I have already had it retrieve from a 585-million token corpus an image of the Son of Man from Campbell’s *English Apocalyptica* using a vector from a 1972 medical paper (case study at [https://github.com/leegee/mutatis-mutandis-ensemble-extract/blob/main/docs/case_study.md](https://github.com/leegee/mutatis-mutandis-ensemble-extract/blob/main/docs/case_study.md)), I propose exploring with the Sussex Digital Humanities Lab the possibility of extending explicitly to Middle English. Harju and van der Goot (2025) propose a method for BERT-modelling Old English.

## Preliminary work, validation and disclosure

My background combines a Sussex BA in English, an EPSRC-funded MSc in Intelligent Systems from COGS, and twenty-seven years of professional software development. I have experience in semantic search and TEI XML, including prototyping in this area, which equips me to conduct the literary-historical analysis and design, implement and evaluate the retrieval system.

My own oculocutaneous albinism fuels a longstanding personal interest in the subject although I intend no auto-biographical intervention. I shall consult the Albinism Fellowship on how findings are framed.

## Timeline

The project is planned over 3.5 years full-time. 

- **Months 1-6:** Scriptural reception and exegetical sources (RQ1); draft initial seed corpus of searches and annotation schema; amass corpora.
    
- **Months 7-12:** Method validation, circularity tests, model expansion assessment; possible article on methodology; upgrade/review milestone.
    
- **Months 13-18:** Retrieval and annotation of Old English/initial early Middle English material (RQ2-3); train models if agreed; possible article on scriptural reception.
    
- **Months 19-24:** Retrieval and annotation of later Middle English and early modern material (RQ2-3).
    
- **Months 25-30:** Analysis of valence across the full corpus (RQ2-3); consult albinism organisations on framing.
    
- **Months 31-36:** Comparative study of  selected texts from White’s period, 1650-1914 (RQ5); write up evaluation of retrieval (RQ4); possible article on valence shift; begin full thesis draft.
    
- **Months 37-42:** Final edits to annotation schema; complete and revise thesis; software release and documentation; submission.

##### Expected core outputs

* Thesis
* Reports and visualisations of semantic neighbourhoods of the subject terms
* Articles as in the 'Timeline' section
* Open release of my software and annotation schema
* Public release of the embeddings for open-access texts, subject to licensing

##### Potential outputs

* Any newly found synonyms and historical polysemy around the subject terms
* MacBERTh trained on Middle English (feasible with compute support)
* A model for Old English


## References

Dickason, K. (2022). ‘Sacred Skin: The Religious Significance of Medieval Scars’. _Signs and Society_, 10(1).

Fabiny, T. (2009). ‘Typology: Pros and Cons in Biblical Hermeneutics and Literary Criticism’. _RILCE: Revista de Filología Hispánica_, 25(1).

Fitzmaurice, S., Robinson, J. A., Alexander, M., Hine, I. C., Mehl, S. and Dallachy, F. (2017). ‘Linguistic DNA: Investigating Conceptual Change in Early Modern English Discourse’. _Studia Neophilologica_, 89(sup1).

Garland-Thomson, R. (1997). _Extraordinary Bodies: Figuring Physical Disability in American Culture and Literature_. New York: Columbia University Press.

Garland-Thomson, R. (2009). _Staring: How We Look_. New York: Oxford University Press.

Garland-Thomson, R. (2011). ‘Misfits: A Feminist Materialist Disability Concept’. _Hypatia_, 26(3).

Hall, A. T. P. (2004). _The Meanings of Elf and Elves in Medieval England_. PhD thesis (Glasgow).

Harju, A. and van der Goot, R. (2025) ‘How to age BERT Well: Continuous Training for Historical Language Adaptation’, in _Proceedings of the First Workshop on Language Models for Low-Resource Languages_. Abu Dhabi: Association for Computational Linguistics.

Hitchcock, T. (2013). ‘Confronting the Digital, or How Academic History Writing Loses the Plot’. _Cultural and Social History_, 10(1).

Langum, V. (2013). ‘Discerning Skin: Complexion, Surgery, and Language in Medieval Confession’. In: Walter, K. L. (ed.), _Reading Skin in Medieval Literature and Culture_. New York: Palgrave Macmillan.

McGillivray, B., Nanni, F. and Beelen, K. (2024). ‘Why Does Digital History Need Diachronic Semantic Search?’ In: Tilton, L., Mimno, D. and Johnson, J. M. (eds.), _Debates in the Digital Humanities_. Minneapolis: University of Minnesota Press.

Metzler, I. (2006). _Disability in Medieval Europe: Thinking about Physical Impairment during the High Middle Ages, c. 1100-1400_. London: Routledge.

Németh, Á. (2021). 'Az arcszín elváltozásának filológiai és antropológiai kérdései az Ószövetségben'. _Studia Universitatis Babeș-Bolyai Theologia Reformata Transylvanica_, 66(1).

Walter, K. L. (ed.) (2013). _Reading Skin in Medieval Literature and Culture_. New York: Palgrave Macmillan.

White, T. (2011). _‘Their Whiteness Is Not Like Ours’: A Social and Cultural History of Albinism and Albino Identities, 1650-1914_. PhD thesis (Manchester).

