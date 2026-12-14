Feature: Health API
  The dev API should persist exercise schedule settings, exercise completion logs, and unhealthy food failure logs.

  @api @health
  Scenario: Update exercise settings, log exercise and diet failure, and clean up
    Given the Tink dev health API is reachable
    When I update health exercise settings to weekdays 1,3,5 and phase progression
    Then the health summary reflects weekdays 1,3,5 and phase progression
    When I mark an exercise log completed for a test date
    Then the health summary includes that exercise log
    When I delete the test exercise log
    Then the health summary no longer includes that exercise log
    When I mark an unhealthy diet failure for a test date
    Then the health summary includes that unhealthy diet log
    When I delete the test unhealthy diet log
    Then the health summary no longer includes that unhealthy diet log
