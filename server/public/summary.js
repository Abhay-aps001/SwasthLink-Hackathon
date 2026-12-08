// SwasthLink patient visit summary (WhatsApp text). Shared by the ASHA app (wa.me button) and the server (automatic Twilio send),
// so both send the same words. Never put the patient's name or phone number in here.
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.SwasthSummary = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  const PLAIN = {
    ROUTINE: 'Routine - the readings look normal today.',
    MONITOR: 'Monitor - some readings need watching. Your ASHA will check again soon.',
    URGENT: 'Urgent - please go to the PHC or hospital now. The PHC doctor has been alerted.',
    RETAKE: 'Retake - a reading was not clear and needs to be taken again.',
  };
  // c: { patient_ref, captured_at, vitals:{spo2,pulse,temp_c,cough_events,listen_s}, level, advice (text or {text}) }
  function text(c) {
    const v = (c && c.vitals) || {}, adv = c.advice && typeof c.advice === 'object' ? c.advice.text : c.advice;
    const d = new Date(c.captured_at || Date.now()).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit' });
    return ['*SwasthLink visit summary*', 'Date: ' + d, 'Patient code: ' + (c.patient_ref || '-'), '',
      'SpO2: ' + (v.spo2 != null ? v.spo2 + '%' : 'not measured'),
      'Pulse: ' + (v.pulse != null ? v.pulse + ' /min' : 'not measured'),
      'Temperature: ' + (v.temp_c != null ? v.temp_c + ' C' : 'not measured'),
      ...(v.cough_events != null ? ['Coughs: ' + v.cough_events + ' in ' + (v.listen_s || 10) + ' s'] : []), '',
      '*Result:* ' + (PLAIN[c.level] || c.level || '-'),
      ...(adv ? ['', '*Doctor advice:* ' + adv] : []), '',
      'If you feel worse: call 108 (ambulance) or 102 (mother and child transport).', '- Your ASHA, via SwasthLink'].join('\n');
  }
  return { text, PLAIN };
});
