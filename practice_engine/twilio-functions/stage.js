// Twilio Serverless Function: /stage
// Stages a question for the voice webhook by storing it in Twilio Sync.
//
// Deploy: paste into Twilio Console > Functions > Services, or use Twilio CLI.
// Dependencies: none beyond Twilio Runtime (Sync client is built in).
// Environment variables: SYNC_SERVICE_SID, AUTH_SECRET

exports.handler = async function (context, event, callback) {
  const response = new Twilio.Response();
  response.appendHeader('Content-Type', 'application/json');
  response.appendHeader('Access-Control-Allow-Origin', '*');
  response.appendHeader('Access-Control-Allow-Methods', 'POST, OPTIONS');
  response.appendHeader('Access-Control-Allow-Headers', 'Content-Type, X-Auth-Token');

  // Handle CORS preflight
  if (event.request && event.request.method === 'OPTIONS') {
    response.setStatusCode(204);
    return callback(null, response);
  }

  // Validate auth token
  const authToken = event.request?.headers?.['x-auth-token'];
  if (!authToken || authToken !== context.AUTH_SECRET) {
    response.setStatusCode(401);
    response.setBody({ error: 'Unauthorized' });
    return callback(null, response);
  }

  // Validate required fields
  const { attempt_id, question_id, question_text, heading } = event;
  if (!attempt_id || !question_id || !question_text || !heading) {
    response.setStatusCode(400);
    response.setBody({ error: 'Missing required fields: attempt_id, question_id, question_text, heading' });
    return callback(null, response);
  }

  try {
    const client = context.getTwilioClient();
    const syncService = client.sync.v1.services(context.SYNC_SERVICE_SID);

    // Create or update a Sync document keyed by attempt_id
    await syncService.documents.create({
      uniqueName: attempt_id,
      data: {
        attempt_id,
        question_id,
        question_text,
        heading,
        staged_at: new Date().toISOString()
      },
      ttl: 3600 // auto-expire after 1 hour
    });

    response.setStatusCode(200);
    response.setBody({ ok: true, attempt_id });
    return callback(null, response);
  } catch (err) {
    console.error('Sync write failed:', err.message);
    response.setStatusCode(500);
    response.setBody({ error: 'Failed to stage question' });
    return callback(null, response);
  }
};
