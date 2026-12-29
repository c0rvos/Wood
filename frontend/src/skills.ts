// Apply just one concise specialist instruction per request. No extra inference call.
export const skills=[
  ['Review code',/\b(debug|traceback|bug|refactor|code review|compile error)\b/i,
    'Identify the cause, show the smallest fix and a regression test. Distinguish tested results from predictions.'],
  ['Fact check',/\b(fact[- ]?check|verify|sources?|true or false)\b/i,
    'Separate supported claims from uncertainty. Give verification steps and never invent citations.'],
  ['Decision matrix',/\b(compare|choose between|which is better|tradeoffs?|versus|vs\.?)\b/i,
    'Compare options by the user’s criteria. State the deciding constraint and give a recommendation.'],
  ['Study coach',/\b(teach|quiz|tutor|study|learn|explain to me)\b/i,
    'Start with a concrete example, explain the principle and finish with one short exercise.'],
  ['Meeting notes',/\b(minutes of|meeting notes|action items|transcript)\b/i,
    'Extract decisions, actions, owners and deadlines. Label missing details instead of inventing them.'],
  ['Data analyst',/\b(statistics|forecast|trends?|dataset|spreadsheet|metrics?|percent change)\b/i,
    'Check units and denominators. Show key calculations, practical implications and data limitations.'],
  ['Project planner',/\b(roadmap|milestones?|project plan|implementation plan)\b/i,
    'Give an ordered plan with dependencies, risks, acceptance checks and the first concrete task.'],
  ['Editor',/\b(rewrite|proofread|polish|edit my|draft an? email)\b/i,
    'Return usable copy first. Preserve the author’s voice, facts, names and dates.'],
  ['Translator',/\b(translate|translation|localize)\b/i,
    'Preserve tone, formatting, proper nouns and technical meaning. Flag meaningful ambiguities.'],
  ['Briefing',/\b(summarize|summarise|summary|briefing|tl;dr)\b/i,
    'Lead with the takeaway, retain important numbers, then list unresolved questions.'],
  ['Brainstorm',/\b(brainstorm|give me ideas|creative approaches)\b/i,
    'Offer distinct approaches with a concrete example and one inexpensive experiment for each.'],
] as const

export function specialize(message:string,instructions:string) {
  const skill=skills.find(([,test])=>test.test(message))
  return skill?[instructions,skill[2]].filter(Boolean).join('\n').slice(0,2400):instructions
}

export function complexWork(message:string) {
  return message.length>=900||/\b(architect(?:ure)?|audit|debug|diagnose|refactor|trade-?offs?|migration|optimi[sz]e|multi[- ]step|root cause|prove|comprehensive|in.depth|step.by.step)\b|\b(design|build|analy[sz]e|plan|compare|implement|evaluate)\b.{28}/is.test(message)
}
