// Twilio Serverless Function: /voice
// Handles incoming calls — greets the caller with the staged question and records their answer.
//
// Deploy: paste into Twilio Console > Functions > Services, or use Twilio CLI.
// Dependencies: none beyond Twilio Runtime (Sync client is built in).
// Environment variables: SYNC_SERVICE_SID, ALLOWED_CALLER

exports.handler = async function (context, event, callback) {
  const twiml = new Twilio.twiml.VoiceResponse();

  // Validate caller — only allow the configured phone number
  const caller = event.From || '';
  const allowed = context.ALLOWED_CALLER || '';
  if (!allowed || caller !== allowed) {
    twiml.say('Sorry, this number is not authorized.');
    twiml.hangup();
    return callback(null, twiml);
  }

  try {
    const client = context.getTwilioClient();
    const syncService = client.sync.v1.services(context.SYNC_SERVICE_SID);

    // List Sync documents sorted by most recent, grab the latest one
    const documents = await syncService.documents.list({ limit: 1, order: 'desc' });

    if (documents.length === 0) {
      twiml.say('No question has been staged. Please stage a question from the app first.');
      twiml.hangup();
      return callback(null, twiml);
    }

    const doc = documents[0];
    const { question_id, heading, attempt_id } = doc.data;

    // Greet with the question info
    twiml.say(
      { voice: 'alice' },
      `You are answering question ${question_id}: ${heading}. Record your answer after the beep.`
    );

    // Build the recording status callback URL with attempt_id
    const baseUrl = `https://${context.DOMAIN_NAME}/recording-status`;
    const statusCallbackUrl = `${baseUrl}?attempt_id=${encodeURIComponent(attempt_id)}`;

    // Record the answer
    twiml.record({
      maxLength: 600,
      playBeep: true,
      recordingStatusCallback: statusCallbackUrl,
      recordingStatusCallbackMethod: 'POST'
    });

    // If caller hangs up before recording, say goodbye
    twiml.say('Thank you. Your answer has been recorded.');

    return callback(null, twiml);
  } catch (err) {
    console.error('Voice handler error:', err.message);
    twiml.say('An error occurred. Please try again.');
    twiml.hangup();
    return callback(null, twiml);
  }
};
