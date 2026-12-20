> English translation of the Japanese original: [CognateSync企画に至った経緯.md](CognateSync企画に至った経緯.md).

I am trying local LLMs on a Mac.
Even with two or three 64GB machines in parallel, memory is insufficient, and the situation continues where a model with sufficient coding performance cannot be run unless it is a pruning model called REAP.
Example: pipenetwork/GLM-5.3-Flash-REAP50-MLX-mixed-4_8bit
    ddalcu/DeepSeek-V4.1-Flash-1017-MLX-Serve-iQ-MLX-Pruned192-2.25bpw
Even among non-pruned models, as a result of specializing in English coding use, an increasing number have deficiencies in multilingual support.
Example: Qwen4-35B-A3B
    STB's verification article (note): in "Counting the Chinese and English Mixed into Qwen4-35B-A3B's Japanese," it quantitatively points out the phenomenon that contamination occurs in over 70% of Japanese responses (about 60% even counting only characters such as Simplified Chinese), regardless of quantization differences (Q4_K_M–Q8_0) or inference tool (llama.cpp, Ollama).
    https://note.com/stb_note/n/n2395bfb38059

These problems often occur in small models specialized for coding use in the model developer's native language, English or Chinese. However, the trade-off between multilingual support and high performance is inherently a problem faced by LLM models in general.
For AI users in regions such as Japan where English or Chinese is not their native language, being unable to develop applications in their own language (such as Japanese) using AI agents is a serious problem.
In addition to the difficulty of writing specifications and implementation instructions in English, screen text in the application itself and comment fields in the source code also reduce usability if they are not in the user's native language.

Due to memory constraints of local LLMs and other factors, defects in native-language use for AI coding in non-mainstream languages are expected to continue, and this is recognized as a long-term issue.

To address this problem, we first developed a Japanese-English translation API proxy called Kakehashi. The idea is that, by sitting between the coding agent and the LLM engine and translating Japanese→English and English→Japanese, end users give instructions in Japanese, development is done internally in English, and return values are converted back to Japanese.
However, coding is a complex task, and an API proxy cannot translate while grasping the whole repository, so stream translation itself had structural limitations.

This was the trigger for planning CognateSync.
First, for a single development project, CognateSync places multiple repositories side by side: English and other minor languages such as Japanese. For clarity, we will write "Japanese" from here on, but the final goal is to allow repositories in other languages such as Korean to be placed side by side as well.
The user feeds Japanese instructions, specifications, and implementation instructions to an AI agent. CognateSync first creates a Japanese-English bilingual dictionary with unique IDs based on the input documents. Next, as coding conventions, it installs into the system a rule that Japanese strings and messages implemented in the application must be converted to English strings with IDs attached, and finally generates a detailed English implementation instruction document (with the bilingual dictionary). At this stage, all Japanese strings and messages not present in the bilingual dictionary are added to it so they can be handled with IDs.

Once generation of the implementation instructions is complete, CognateSync creates the English repository and builds the application in English following the English implementation instructions.
After the build session ends, CognateSync creates the Japanese repository and translates all source code into Japanese using the bilingual dictionary, with the IDs contained in the English source code as clues.
Once translation is complete, it audits the translation: whether source code functionality is identical, whether the translation is appropriate, whether ID references are preserved, and so on.
Finally, CognateSync creates the Japanese deployment repository and generates source code with all bilingual dictionary IDs removed from the source code.
When the audit is complete, CognateSync reports the Japanese deployment repository as the deliverable.

The user refers to the Japanese deployment repository to check the implementation state and give correction instructions. CognateSync translates the correction instructions into English using the same procedure as the first time, modifies the English repository, modifies the Japanese repository, performs an audit, modifies the Japanese deployment repository, and reports the Japanese deployment repository as the deliverable.

Discussion point: the LLM model for translation
While pruned LLM models with low Japanese performance are used as the mainstay of development, translation requires a model with high Japanese-English translation performance and some coding knowledge.
Current candidates are
    pfnet/plamo-3-translate-31b-MLX-4bit
