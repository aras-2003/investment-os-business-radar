// Appended only to the exact synthetic gateway prefix, never the deployed worker.
async function directCase(handler, ticker, mode, expected, calls, status) {
  active=seriesFixture(ticker,new Date());
  active.mode=mode;
  let input={operation:"wake_claimed_capture",execution_id:execution,claim_token:token};
  if(mode==="bad_token")input.claim_token="2".repeat(64);
  if(mode==="bad_input")input.ticker=ticker;
  if(mode==="old_operation")input.operation="claimed_capture";
  if(mode==="legacy")input={operation:"probe",ticker};
  const supplied=mode==="spoof" ? {apikey:"UNTRUSTED_CALLER",authorization:"Bearer UNTRUSTED_CALLER"} : {};
  const request=new Request(fixtureOrigin,{method:"POST",headers:supplied,body:JSON.stringify(input)});
  const response=await handler(request);
  const output=await response.json();
  check(active.unexpected===0 && active.calls.join(",")===calls,"CALL_ORDER_"+mode);
  check(response.status===expected && output.status===status,"STATUS_"+mode);
  check(!Object.hasOwn(output,"body_base64")&&!Object.hasOwn(output,"selected")&&!Object.hasOwn(output,"source_url")
      && !Object.hasOwn(output,"receipt")&&!Object.hasOwn(output,"result_ref"),"RESPONSE_LEAK_"+mode);
  if(calls.includes("submit"))check(Object.keys(output).length===1,"STATUS_ONLY_"+mode);
}
export const Deno={
  env:{get:fixtureEnv},
  serve(handler){return globalThis.Deno.serve(async()=>{
    let count=0;
    for(const ticker of Object.keys(routes)){
      await directCase(handler,ticker,"valid",200,"claim,identity,eod,submit","SUCCEEDED"); count++;
    }
    await directCase(handler,"IUIT","spoof",200,"claim,identity,eod,submit","SUCCEEDED"); count++;
    const negative=[
      ["bad_token",409,"claim","INGESTION_BLOCKED"],["bad_input",400,"","INGESTION_BLOCKED"],
      ["denied",409,"claim","INGESTION_BLOCKED"],["claim_error",409,"claim","INGESTION_BLOCKED"],
      ["wrong_symbol",409,"claim","INGESTION_BLOCKED"],["wrong_pair",409,"claim","INGESTION_BLOCKED"],
      ["identity_denied",409,"claim,identity","CAPTURE_REJECTED"],
      ["bad_media",409,"claim,identity,eod","CAPTURE_REJECTED"],
      ["bad_calendar",409,"claim,identity,eod","CAPTURE_REJECTED"],
      ["submit_error",503,"claim,identity,eod,submit","RECEIPT_UNCONFIRMED"],
      ["submit_wrong_id",503,"claim,identity,eod,submit","RECEIPT_UNCONFIRMED"],
      ["submit_failed",503,"claim,identity,eod,submit","RECEIPT_UNCONFIRMED"],
      ["old_operation",403,"","INGESTION_BLOCKED"],["legacy",403,"","INGESTION_BLOCKED"]
    ];
    for(const [mode,code,calls,status] of negative)await directCase(handler,"IUIT",mode,code,calls,status);
    console.log(JSON.stringify({status:"PASS",positive:count,negative:negative.length,
      live_provider_requests:0,live_database_requests:0}));
  });}
};
