//! Journal local borné. Les contrôles sans changement ne remplacent jamais un transfert confirmé.
use crate::auctions::AuctionOutcome;
use crate::sync::{PullOutcome, SyncOutcome};
use serde::{Deserialize, Serialize};
use std::collections::VecDeque;

const LIMIT: usize = 80;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct Timed<T> {
    pub at: u64,
    pub data: T,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(tag = "kind", content = "results", rename_all = "snake_case")]
pub enum Event {
    Sync(Vec<SyncOutcome>),
    Pull(PullOutcome),
    Auctions(Vec<AuctionOutcome>),
    Addon(String),
}

#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq, Eq)]
#[serde(default)]
pub struct Activity {
    pub entries: VecDeque<Timed<Event>>,
    pub sent: Option<Timed<Vec<SyncOutcome>>>,
    pub restored: Option<Timed<PullOutcome>>,
    pub scan: Option<Timed<Vec<AuctionOutcome>>>,
}

impl Activity {
    pub fn record(&mut self, at: u64, event: Event) {
        let mut repeatable = false;
        match &event {
            Event::Sync(rows) => {
                let sent: Vec<_> = rows
                    .iter()
                    .filter(|r| matches!(r, SyncOutcome::Sent { .. }))
                    .cloned()
                    .collect();
                if !sent.is_empty() {
                    self.sent = Some(Timed { at, data: sent });
                } else {
                    repeatable = true;
                }
            }
            Event::Pull(done @ PullOutcome::Completed { .. }) => {
                self.restored = Some(Timed {
                    at,
                    data: done.clone(),
                });
            }
            Event::Auctions(rows) => {
                if rows.iter().all(|r| matches!(r, AuctionOutcome::NotAllowed)) {
                    self.scan = None;
                    self.entries
                        .retain(|r| !matches!(r.data, Event::Auctions(_)));
                    return;
                }
                let sent: Vec<_> = rows
                    .iter()
                    .filter(|r| matches!(r, AuctionOutcome::Sent { .. }))
                    .cloned()
                    .collect();
                if !sent.is_empty() {
                    self.scan = Some(Timed { at, data: sent });
                } else if rows
                    .iter()
                    .all(|r| matches!(r, AuctionOutcome::Unchanged { .. }))
                    && !matches!(self.latest_auctions(), Some(previous) if previous.iter().any(|r| matches!(r, AuctionOutcome::Failed { .. })))
                {
                    // Ne pas remplir le journal avec un contrôle HDV à chaque /reload.
                    return;
                } else {
                    repeatable = true;
                }
            }
            _ => repeatable = true,
        }
        if repeatable && self.entries.front().is_some_and(|old| old.data == event) {
            self.entries.pop_front();
        }
        self.entries.push_front(Timed { at, data: event });
        self.entries.truncate(LIMIT);
    }

    fn latest_auctions(&self) -> Option<&[AuctionOutcome]> {
        self.entries.iter().find_map(|entry| match &entry.data {
            Event::Auctions(rows) => Some(rows.as_slice()),
            _ => None,
        })
    }

    /// Une alerte par flux, levée dès qu'un nouveau résultat le permet.
    pub fn issue(&self) -> Option<&'static str> {
        let sync = self.entries.iter().find_map(|e| match &e.data {
            Event::Sync(rows) => Some(rows),
            _ => None,
        });
        if sync.is_some_and(|rows| rows.iter().any(|o| matches!(o, SyncOutcome::Failed { .. }))) {
            return Some("Envoi au site incomplet. Réessaie depuis l’aperçu.");
        }
        // Une relecture du même fichier n'indique pas si le site a accepté son contenu.
        if self.sent.as_ref().is_some_and(|sent| {
            sent.data.iter().any(|o| {
                matches!(
                    o,
                    SyncOutcome::Sent {
                        attention: true,
                        ..
                    }
                )
            })
        }) {
            return Some("Envoi reçu avec des éléments à vérifier sur le site.");
        }
        let pull = self.entries.iter().find_map(|e| match &e.data {
            Event::Pull(outcome) => Some(outcome),
            _ => None,
        });
        if matches!(pull, Some(PullOutcome::Failed { .. })) {
            return Some("Impossible de récupérer les données du site.");
        }
        if self.latest_auctions().is_some_and(|rows| {
            rows.iter()
                .any(|o| matches!(o, AuctionOutcome::Failed { .. }))
        }) {
            return Some("Le dernier scan de l’hôtel des ventes n’a pas pu être envoyé.");
        }
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::Config;
    use crate::sync::Catalogue;

    #[test]
    fn controls_keep_confirmed_transfers_across_restarts() {
        let dir = tempfile::tempdir().unwrap();
        let mut cfg = Config::default();
        let log = &mut cfg.activity;
        log.record(
            1,
            Event::Sync(vec![SyncOutcome::Sent {
                account: "A".into(),
                summary: "1 créé".into(),
                characters: vec!["Thrall".into()],
                attention: false,
            }]),
        );
        log.record(
            2,
            Event::Pull(PullOutcome::Completed {
                characters: 1,
                accounts: vec!["A".into()],
                created: vec![],
                catalogue: Some(Catalogue {
                    at: 2,
                    recipes: 120,
                }),
            }),
        );
        log.record(3, Event::Pull(PullOutcome::GameRunning));
        for at in 4..10 {
            log.record(
                at,
                Event::Sync(vec![SyncOutcome::Unchanged {
                    account: "A".into(),
                }]),
            );
        }
        cfg.save_to(dir.path()).unwrap();
        let mut restored = Config::load_from(dir.path()).unwrap();
        assert_eq!(cfg, restored);
        let log = &restored.activity;
        assert_eq!(log.entries.len(), 4);
        assert_eq!(log.entries[0].at, 9);
        assert_eq!(log.sent.as_ref().unwrap().at, 1);
        assert_eq!(log.restored.as_ref().unwrap().at, 2);
        assert!(log.issue().is_none());
        restored.clear_activity();
        assert_eq!(restored.activity, Activity::default());
    }

    #[test]
    fn unchanged_files_do_not_acknowledge_rejected_actions() {
        let mut log = Activity::default();
        let sent = |attention| {
            Event::Sync(vec![SyncOutcome::Sent {
                account: "A".into(),
                summary: String::new(),
                characters: vec![],
                attention,
            }])
        };
        log.record(1, sent(true));
        log.record(
            2,
            Event::Sync(vec![SyncOutcome::Unchanged {
                account: "A".into(),
            }]),
        );
        assert!(log.issue().is_some());
        log.record(3, sent(false));
        assert!(log.issue().is_none());
    }

    #[test]
    fn a_success_in_another_channel_does_not_clear_failures() {
        let mut log = Activity::default();
        log.record(
            1,
            Event::Sync(vec![SyncOutcome::Failed {
                account: "A".into(),
                error: "Réseau".into(),
            }]),
        );
        log.record(
            2,
            Event::Auctions(vec![AuctionOutcome::Sent {
                house: "A".into(),
                scanned_at: 1,
                items: 3,
            }]),
        );
        assert!(log.issue().is_some());
        log.record(
            3,
            Event::Sync(vec![SyncOutcome::Duplicate {
                account: "A".into(),
            }]),
        );
        assert!(log.issue().is_none());
        log.record(4, Event::Auctions(vec![AuctionOutcome::NotAllowed]));
        assert!(log.scan.is_none());
        for i in 5..110 {
            log.record(i, Event::Addon(i.to_string()));
        }
        assert_eq!(log.entries.len(), LIMIT);
    }
}
