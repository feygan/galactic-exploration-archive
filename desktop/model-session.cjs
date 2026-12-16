// Workers run in a serial queue. Session state belongs to the desktop process
// so a window reload, archive switch or failed request cannot reset a check.
module.exports = function modelSession() {
  const pending = new Set(["text", "image"]);
  let menu;
  return {
    workerArgs() {
      return [...pending].flatMap(kind => ["--check-model", kind]);
    },
    receive(operation, response) {
      const { modelChecks, ...reply } = response;
      if (modelChecks) {
        for (const kind of modelChecks.checked) pending.delete(kind);
        if (modelChecks.menu?.account) menu = modelChecks.menu;
      }
      if (reply.ok && operation === "refreshModels") menu = reply.result;
      if (menu && reply.result?.settings?.modelChoices) reply.result.settings.modelChoices = menu;
      return reply;
    },
  };
};
