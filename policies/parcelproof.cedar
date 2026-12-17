// ParcelProof access policies (Cedar).
// Every API route and every agent tool call asks these policies first.
// Every policy carries an @id; the app maps Cedar's decision reasons back to these IDs for the audit log.
// Cedar denies by default: anything not permitted below is refused.

// ---------------------------------------------------------------- customers

@id("customer-list-orders")
permit (principal is User, action == Action::"ListOrders", resource is App)
  when { principal.role == "customer" };

@id("customer-own-order")
permit (principal is User, action == Action::"ViewOrder", resource is Order)
  when { principal.role == "customer" && resource.customer == principal };

@id("customer-start-unboxing")
permit (principal is User, action == Action::"StartSession", resource is Order)
  when {
    principal.role == "customer" &&
    resource.customer == principal &&
    (context.mode == "unboxing" || context.mode == "followup")
  };

@id("session-owner-capture")
permit (
  principal is User,
  action in [Action::"UploadChunk", Action::"PostEvent", Action::"Finalize"],
  resource is Session
)
  when { resource.owner == principal && resource.status == "open" };

@id("customer-own-case")
permit (
  principal is User,
  action in [Action::"ViewCase", Action::"SendNotice", Action::"StartFollowup"],
  resource is Case
)
  when { principal.role == "customer" && resource.customer == principal };

// ---------------------------------------------------------------- reviewers (seller side)

@id("reviewer-queue")
permit (principal is User, action == Action::"ReviewQueue", resource is App)
  when { principal.role == "reviewer" };

@id("reviewer-seller-order")
permit (principal is User, action in [Action::"ViewOrder", Action::"PrintSeal"], resource is Order)
  when { principal.role == "reviewer" && resource.seller_id == principal.seller_id };

@id("reviewer-start-packing")
permit (principal is User, action == Action::"StartSession", resource is Order)
  when {
    principal.role == "reviewer" &&
    resource.seller_id == principal.seller_id &&
    context.mode == "packing"
  };

@id("reviewer-seller-case")
permit (
  principal is User,
  action in [Action::"ViewCase", Action::"ViewRiskSignals", Action::"Decide", Action::"AskAgent"],
  resource is Case
)
  when { principal.role == "reviewer" && resource.seller_id == principal.seller_id };

// ---------------------------------------------------------------- everyone

// Each signed-in user reads only their own notifications (the query filters by the caller's ID).
@id("own-notifications")
permit (principal is User, action == Action::"ListNotifications", resource is App);

// ---------------------------------------------------------------- the Strands evidence assistant

@id("agent-read-and-draft")
permit (
  principal == Agent::"evidence-assistant",
  action in [
    Action::"ReadCase",
    Action::"ReadItemEvidence",
    Action::"ReadCoverage",
    Action::"ReadIntegrity",
    Action::"DraftNotice",
    Action::"SuggestFollowup"
  ],
  resource is Case
);

@id("agent-never-decides")
forbid (
  principal == Agent::"evidence-assistant",
  action in [Action::"Decide", Action::"SetItemStatus", Action::"SendNotice"],
  resource
);

// ---------------------------------------------------------------- nobody sets item statuses by request

@id("statuses-come-from-code")
forbid (principal, action == Action::"SetItemStatus", resource);
