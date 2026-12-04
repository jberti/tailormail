import { ScrollView, Text } from "react-native";
import { ChangePasswordForm } from "../../src/ChangePassword";
import { useAuth } from "../../src/auth";
import { Button, Card, Muted, colors } from "../../src/ui";

export default function Account() {
  const { user, signOut } = useAuth();
  return (
    <ScrollView style={{ backgroundColor: colors.bg }} contentContainerStyle={{ padding: 12 }}>
      <Card>
        <Text style={{ fontWeight: "700", fontSize: 16 }}>{user?.email}</Text>
        <Muted>Role: {user?.role}</Muted>
        <Muted>
          Users, credentials, email delivery settings, CSV import and the audit log are only available in the web app.
        </Muted>
        <Button label="Sign out" variant="danger" onPress={() => void signOut()} />
      </Card>
      <ChangePasswordForm />
    </ScrollView>
  );
}
