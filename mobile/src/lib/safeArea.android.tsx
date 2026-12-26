import React from 'react';
import { View, type ViewProps } from 'react-native';

export interface EdgeInsets {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

const ZERO: EdgeInsets = { top: 0, right: 0, bottom: 0, left: 0 };

export function SafeAreaProvider({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}

export function SafeAreaView({ children, style, ...rest }: ViewProps) {
  return (
    <View style={style} {...rest}>
      {children}
    </View>
  );
}

export function useSafeAreaInsets(): EdgeInsets {
  return ZERO;
}
